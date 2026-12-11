"""Serve os arquivos dos apps em /apps/<slug>/... (Caddy manda /apps/* pro backend)."""

from urllib.parse import quote

from django.conf import settings
from django.http import HttpResponse, HttpResponseNotAllowed, HttpResponseRedirect
from django.utils.html import escape
from django.views.decorators.clickjacking import xframe_options_sameorigin

from webapps.models import WebApp, WebAppFile
from webapps.services import can_use, user_from_cookies


def _page(status: int, title: str, text: str) -> HttpResponse:
    home = escape(settings.FRONTEND_URL)
    html = f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(title)}</title>
<style>body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#0a0a0a;color:#e5e5e5;
font:15px/1.5 system-ui,sans-serif;padding:16px}}main{{max-width:420px;text-align:center}}
h1{{font-size:20px;font-weight:500;margin:0 0 8px}}p{{color:#a3a3a3;margin:0 0 20px}}
a{{display:inline-block;background:#f97316;color:#fff;text-decoration:none;padding:10px 18px;
border-radius:8px;font-weight:700;font-size:12px;letter-spacing:.05em;text-transform:uppercase}}</style>
</head><body><main><h1>{escape(title)}</h1><p>{escape(text)}</p>
<a href="{home}/">Ir para a área de membros</a></main></body></html>"""
    return HttpResponse(html, status=status, content_type='text/html; charset=utf-8')


@xframe_options_sameorigin
def serve_webapp(request, slug: str, path: str = ''):
    if request.method not in ('GET', 'HEAD'):
        return HttpResponseNotAllowed(['GET', 'HEAD'])

    app = WebApp.objects.filter(slug=slug).first()
    if not app:
        return _page(404, 'App não encontrado', 'Confira o link ou volte para a área de membros.')

    user = user_from_cookies(request)
    if not user:
        # Login devolve pra cá: `voltar` relativo, o front resolve contra a origem da API.
        return HttpResponseRedirect(
            f'{settings.FRONTEND_URL}/login?voltar={quote(request.get_full_path(), safe="")}'
        )

    if not app.is_active and not user.is_staff:
        return _page(404, 'App indisponível', 'Este app não está disponível no momento.')
    if not can_use(user, app):
        return _page(
            403,
            'Sem acesso',
            'Este app faz parte de um curso que não está liberado na sua conta.',
        )

    if path == '' or path.endswith('/'):
        path += 'index.html'
    f = WebAppFile.objects.filter(app=app, path=path).defer('content').first()
    if not f:
        return _page(404, 'Arquivo não encontrado', f'O app não tem o arquivo {path}.')

    etag = f'"{f.etag}"'
    if request.headers.get('If-None-Match') == etag:
        resp = HttpResponse(status=304)
    else:
        resp = HttpResponse(bytes(f.content), content_type=f.content_type)
    resp['ETag'] = etag
    # private: depende do login. no-cache: revalida sempre (ETag), então zip novo vale na hora.
    resp['Cache-Control'] = 'private, no-cache'
    resp['X-Content-Type-Options'] = 'nosniff'
    resp['Referrer-Policy'] = 'same-origin'
    return resp


def redirect_with_slash(request, slug: str):
    return HttpResponseRedirect(f'/apps/{slug}/')
