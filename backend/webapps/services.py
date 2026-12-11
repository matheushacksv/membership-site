"""Regras do recurso Apps: extração do .zip, acesso e autenticação por cookie."""

import hashlib
import mimetypes
import posixpath
import zipfile
from dataclasses import dataclass

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from ninja_jwt.exceptions import TokenError
from ninja_jwt.settings import api_settings
from ninja_jwt.tokens import AccessToken, RefreshToken

from courses.helpers import _has_course_access
from webapps.models import WebApp, WebAppFile

MAX_ZIP_BYTES = 20 * 1024 * 1024  # upload
MAX_TOTAL_BYTES = 50 * 1024 * 1024  # descompactado (contra zip bomb)
MAX_FILES = 500
STATE_MAX_BYTES = 1024 * 1024  # corpo do PUT /state

JUNK_NAMES = {'.DS_Store', 'Thumbs.db', 'desktop.ini'}

# mimetypes do python:slim não conhece tudo; estes são os que um app web usa.
CONTENT_TYPES = {
    '.html': 'text/html; charset=utf-8',
    '.htm': 'text/html; charset=utf-8',
    '.js': 'text/javascript; charset=utf-8',
    '.mjs': 'text/javascript; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.json': 'application/json',
    '.map': 'application/json',
    '.webmanifest': 'application/manifest+json',
    '.svg': 'image/svg+xml',
    '.png': 'image/png',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.gif': 'image/gif',
    '.webp': 'image/webp',
    '.avif': 'image/avif',
    '.ico': 'image/x-icon',
    '.woff': 'font/woff',
    '.woff2': 'font/woff2',
    '.ttf': 'font/ttf',
    '.otf': 'font/otf',
    '.mp3': 'audio/mpeg',
    '.mp4': 'video/mp4',
    '.webm': 'video/webm',
    '.pdf': 'application/pdf',
    '.wasm': 'application/wasm',
    '.txt': 'text/plain; charset=utf-8',
    '.md': 'text/plain; charset=utf-8',
    '.csv': 'text/csv; charset=utf-8',
    '.xml': 'application/xml',
}


class ZipError(ValueError):
    """Zip inválido: a mensagem vai direto pra staff."""


@dataclass
class ExtractedFile:
    path: str
    content: bytes


def _content_type(path: str) -> str:
    ext = posixpath.splitext(path)[1].lower()
    return CONTENT_TYPES.get(ext) or mimetypes.guess_type(path)[0] or 'application/octet-stream'


def _clean_path(name: str) -> str | None:
    """Nome dentro do zip → caminho relativo seguro. None = lixo a ignorar."""
    name = name.replace('\\', '/')
    parts = [p for p in name.split('/') if p not in ('', '.')]
    if not parts or '__MACOSX' in parts or parts[-1] in JUNK_NAMES:
        return None
    if name.startswith('/') or '..' in parts or ':' in parts[0]:
        raise ZipError(f'Caminho inválido no zip: {name}')
    return '/'.join(parts)


def extract_zip(fileobj) -> list[ExtractedFile]:
    """Lê o zip e devolve os arquivos do app. Aceita index.html na raiz ou dentro de uma
    única pasta (o "Compactar pasta" do sistema faz isso): a pasta é removida do caminho."""
    try:
        zf = zipfile.ZipFile(fileobj)
    except zipfile.BadZipFile as e:
        raise ZipError('Arquivo não é um .zip válido') from e

    entries = []
    for info in zf.infolist():
        if info.is_dir():
            continue
        path = _clean_path(info.filename)
        if path:
            entries.append((info, path))

    if not entries:
        raise ZipError('O zip está vazio')
    if len(entries) > MAX_FILES:
        raise ZipError(f'O zip tem {len(entries)} arquivos (máximo {MAX_FILES})')
    if sum(info.file_size for info, _ in entries) > MAX_TOTAL_BYTES:
        raise ZipError(f'Descompactado passa de {MAX_TOTAL_BYTES // (1024 * 1024)} MB')

    paths = [p for _, p in entries]
    if 'index.html' not in paths:
        tops = {p.split('/', 1)[0] for p in paths}
        if len(tops) == 1 and all('/' in p for p in paths):
            prefix = tops.pop() + '/'
            entries = [(info, p[len(prefix):]) for info, p in entries]
            paths = [p for _, p in entries]
    if 'index.html' not in paths:
        raise ZipError('O zip precisa ter um index.html na raiz')
    if len(set(paths)) != len(paths):
        raise ZipError('O zip tem arquivos repetidos')

    out, total = [], 0
    for info, path in entries:
        with zf.open(info) as f:
            data = f.read(MAX_TOTAL_BYTES - total + 1)
        total += len(data)
        if total > MAX_TOTAL_BYTES:
            raise ZipError(f'Descompactado passa de {MAX_TOTAL_BYTES // (1024 * 1024)} MB')
        out.append(ExtractedFile(path=path, content=data))
    return out


@transaction.atomic
def replace_files(app: WebApp, files: list[ExtractedFile]) -> None:
    """Troca todos os arquivos do app de uma vez (quem estiver usando vê o antigo ou o novo)."""
    WebAppFile.objects.filter(app=app).delete()
    WebAppFile.objects.bulk_create(
        WebAppFile(
            app=app,
            path=f.path,
            content=f.content,
            content_type=_content_type(f.path),
            size=len(f.content),
            etag=hashlib.sha256(f.content).hexdigest()[:32],
        )
        for f in files
    )
    app.file_count = len(files)
    app.total_size = sum(len(f.content) for f in files)
    app.uploaded_at = timezone.now()
    app.save(update_fields=['file_count', 'total_size', 'uploaded_at', 'updated_at'])


def user_from_cookies(request):
    """Usuário do login da plataforma lido dos cookies `access`/`refresh` que o Nuxt grava.

    O app roda no mesmo domínio e não tem como mandar o header Authorization, então lê o
    cookie. Cai no `refresh` (7 dias) quando o `access` (30 min) expirou: o aluno passa
    tempo no app sem a área de membros aberta pra renovar, e perder a gravação por isso
    seria pior. CSRF: cookie é SameSite=Lax e o PUT exige Content-Type JSON."""
    User = get_user_model()
    for name, token_cls in (('access', AccessToken), ('refresh', RefreshToken)):
        raw = request.COOKIES.get(name)
        if not raw:
            continue
        try:
            token = token_cls(raw)
        except TokenError:
            continue
        user = User.objects.filter(pk=token.get(api_settings.USER_ID_CLAIM), is_active=True).first()
        if user:
            return user
    return None


def can_use(user, app: WebApp) -> bool:
    if user.is_staff:
        return True
    if not app.is_active:
        return False
    return app.course_id is None or _has_course_access(user, app.course_id)
