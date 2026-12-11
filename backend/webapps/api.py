import json
import re

from django.db import IntegrityError
from django.db.models import Count
from django.http import HttpResponse
from ninja import File, Form, Router, Status
from ninja.files import UploadedFile
from ninja_jwt.authentication import JWTAuth

from core.utils.errors import Error
from core.utils.permissions import staff_required
from courses.models import Course
from webapps.models import WebApp, WebAppFile, WebAppState
from webapps.schemas import WebAppFileOut, WebAppOut, WebAppUpdateIn
from webapps.services import (
    MAX_ZIP_BYTES,
    STATE_MAX_BYTES,
    ZipError,
    can_use,
    extract_zip,
    replace_files,
    user_from_cookies,
)

SLUG_RE = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')

# ---------------------------------------------------------------- estado do aluno
# Chamado pelo próprio app (mesmo domínio, cookie). Aceita também Bearer p/ testes/integrações.
router = Router(tags=['Apps'])


def cookie_jwt(request):
    return user_from_cookies(request)


STATE_AUTH = [JWTAuth(), cookie_jwt]


def _json(status: int, body=None) -> HttpResponse:
    resp = HttpResponse(
        json.dumps(body, ensure_ascii=False) if body is not None else b'',
        status=status,
        content_type='application/json',
    )
    resp['Cache-Control'] = 'no-store'
    return resp


def _app_for(request, slug: str):
    """(app, None) se o usuário pode usar; senão (None, resposta de erro)."""
    app = WebApp.objects.filter(slug=slug).first()
    if not app:
        return None, _json(404, {'detail': 'App não encontrado'})
    if not can_use(request.auth, app):
        return None, _json(403, {'detail': 'Sem acesso a este app'})
    return app, None


@router.get('/{slug}/state', auth=STATE_AUTH, response={200: dict, 204: None, 403: Error, 404: Error})
def get_state(request, slug: str):
    """200 com o JSON salvo, ou 204 se o aluno ainda não salvou nada neste app."""
    app, err = _app_for(request, slug)
    if err:
        return err
    st = WebAppState.objects.filter(app=app, user=request.auth).first()
    return _json(200, st.state) if st else _json(204)


@router.put(
    '/{slug}/state',
    auth=STATE_AUTH,
    response={204: None, 400: Error, 403: Error, 404: Error, 413: Error, 415: Error},
)
def put_state(request, slug: str):
    """Grava o JSON inteiro do corpo (substitui o anterior). Content-Type JSON obrigatório:
    é também a proteção CSRF (form de outro site não consegue mandar JSON com cookie)."""
    app, err = _app_for(request, slug)
    if err:
        return err
    if not request.content_type.startswith('application/json'):
        return _json(415, {'detail': 'Envie Content-Type: application/json'})
    if int(request.META.get('CONTENT_LENGTH') or 0) > STATE_MAX_BYTES:
        return _json(413, {'detail': 'Estado passa de 1 MB'})
    body = request.body
    if len(body) > STATE_MAX_BYTES:
        return _json(413, {'detail': 'Estado passa de 1 MB'})
    try:
        state = json.loads(body)
    except ValueError:
        return _json(400, {'detail': 'JSON inválido'})
    WebAppState.objects.update_or_create(app=app, user=request.auth, defaults={'state': state})
    return _json(204)


# ---------------------------------------------------------------- admin (staff)
admin_router = Router(tags=['Apps (admin)'])


def _out(app: WebApp, users_count: int | None = None) -> WebAppOut:
    if users_count is None:
        users_count = app.states.count()
    return WebAppOut(
        id=app.id,
        slug=app.slug,
        name=app.name,
        course_id=app.course_id,
        course_name=app.course.name if app.course_id else None,
        is_active=app.is_active,
        file_count=app.file_count,
        total_size=app.total_size,
        uploaded_at=app.uploaded_at,
        users_count=users_count,
    )


def _read_zip(file: UploadedFile):
    if file.size and file.size > MAX_ZIP_BYTES:
        raise ZipError(f'O zip passa de {MAX_ZIP_BYTES // (1024 * 1024)} MB')
    return extract_zip(file.file)


@admin_router.get('', response={200: list[WebAppOut], 403: Error})
def list_apps(request):
    staff_required(request)
    apps = WebApp.objects.select_related('course').annotate(n_users=Count('states'))
    return Status(200, [_out(a, a.n_users) for a in apps])


@admin_router.post('', response={201: WebAppOut, 400: Error, 403: Error})
def create_app(
    request,
    file: File[UploadedFile],
    name: str = Form(...),
    slug: str = Form(...),
    course_id: int | None = Form(None),
    is_active: bool = Form(True),
):
    staff_required(request)
    slug = slug.strip().lower()
    if not SLUG_RE.match(slug) or len(slug) > 60:
        return Status(400, Error(detail='Endereço inválido: use letras minúsculas, números e hífen'))
    if WebApp.objects.filter(slug=slug).exists():
        return Status(400, Error(detail='Já existe um app com esse endereço'))
    course = None
    if course_id:
        course = Course.objects.filter(id=course_id).first()
        if not course:
            return Status(400, Error(detail='Curso não encontrado'))
    try:
        files = _read_zip(file)
    except ZipError as e:
        return Status(400, Error(detail=str(e)))
    try:
        app = WebApp.objects.create(
            slug=slug, name=name.strip() or slug, course=course, is_active=is_active
        )
    except IntegrityError:
        return Status(400, Error(detail='Já existe um app com esse endereço'))
    replace_files(app, files)
    return Status(201, _out(app, 0))


@admin_router.patch('/{app_id}', response={200: WebAppOut, 400: Error, 403: Error, 404: Error})
def update_app(request, app_id: int, data: WebAppUpdateIn):
    staff_required(request)
    app = WebApp.objects.filter(id=app_id).first()
    if not app:
        return Status(404, Error(detail='App não encontrado'))
    if data.name is not None:
        app.name = data.name.strip() or app.name
    if data.clear_course:
        app.course = None
    elif data.course_id is not None:
        course = Course.objects.filter(id=data.course_id).first()
        if not course:
            return Status(400, Error(detail='Curso não encontrado'))
        app.course = course
    if data.is_active is not None:
        app.is_active = data.is_active
    app.save()
    return Status(200, _out(app))


@admin_router.post('/{app_id}/upload', response={200: WebAppOut, 400: Error, 403: Error, 404: Error})
def upload_app(request, app_id: int, file: File[UploadedFile]):
    """Troca o zip do app. Os dados que os alunos já salvaram ficam."""
    staff_required(request)
    app = WebApp.objects.filter(id=app_id).first()
    if not app:
        return Status(404, Error(detail='App não encontrado'))
    try:
        files = _read_zip(file)
    except ZipError as e:
        return Status(400, Error(detail=str(e)))
    replace_files(app, files)
    return Status(200, _out(app))


@admin_router.get('/{app_id}/files', response={200: list[WebAppFileOut], 403: Error})
def list_app_files(request, app_id: int):
    staff_required(request)
    rows = WebAppFile.objects.filter(app_id=app_id).order_by('path').values('path', 'size', 'content_type')
    return Status(200, list(rows))


@admin_router.delete('/{app_id}', response={204: None, 403: Error, 404: Error})
def delete_app(request, app_id: int):
    """Exclui o app, os arquivos e os dados salvos pelos alunos."""
    staff_required(request)
    deleted, _ = WebApp.objects.filter(id=app_id).delete()
    if not deleted:
        return Status(404, Error(detail='App não encontrado'))
    return Status(204, None)
