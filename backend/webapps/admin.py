from django.contrib import admin

from .models import WebApp, WebAppState


@admin.register(WebApp)
class WebAppAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'course', 'is_active', 'file_count', 'uploaded_at')


@admin.register(WebAppState)
class WebAppStateAdmin(admin.ModelAdmin):
    list_display = ('app', 'user', 'updated_at')
    raw_id_fields = ('user',)
