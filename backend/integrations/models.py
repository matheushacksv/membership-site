from django.db import models


class OpenWAConfig(models.Model):
    """Config singleton (pk=1) do gateway OpenWA pra WhatsApp. Editável no painel admin.
    api_key é segredo (header X-API-Key, papel OPERATOR basta), só trafega por rota
    staff, nunca no front público."""

    base_url = models.URLField(blank=True)
    session_id = models.CharField(max_length=120, blank=True)
    api_key = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def load(cls) -> 'OpenWAConfig':
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def ready(self) -> bool:
        return self.is_active and bool(self.base_url and self.session_id and self.api_key)

    def __str__(self) -> str:
        return f'OpenWAConfig(session={self.session_id!r}, active={self.is_active})'


class PandaConfig(models.Model):
    """Config singleton (pk=1) da API do Panda Video. Usada só pra buscar a duração dos
    vídeos e preencher Lesson.duration_seconds automático (carga horária do certificado).
    api_key é segredo, só trafega por rota staff."""

    base_url = models.URLField(blank=True, default='https://api-v2.pandavideo.com.br')
    api_key = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def load(cls) -> 'PandaConfig':
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def ready(self) -> bool:
        return self.is_active and bool(self.base_url and self.api_key)

    def __str__(self) -> str:
        return f'PandaConfig(active={self.is_active})'
