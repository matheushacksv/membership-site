from django.contrib import admin

from .models import OpenWAConfig, PandaConfig


@admin.register(OpenWAConfig)
class OpenWAConfigAdmin(admin.ModelAdmin):
    list_display = ('session_id', 'is_active', 'updated_at')


@admin.register(PandaConfig)
class PandaConfigAdmin(admin.ModelAdmin):
    list_display = ('base_url', 'is_active', 'updated_at')
