from django.contrib import admin
from django.urls import path

from webapps.views import redirect_with_slash, serve_webapp

from .api import api

urlpatterns = [
    path('dj-admin/', admin.site.urls),
    path('api/', api.urls),
    # Apps estáticos subidos pela staff (zip). Caddy encaminha /apps/* pro backend.
    path('apps/<slug:slug>', redirect_with_slash),
    path('apps/<slug:slug>/', serve_webapp),
    path('apps/<slug:slug>/<path:path>', serve_webapp),
]
