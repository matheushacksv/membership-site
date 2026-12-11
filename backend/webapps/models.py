from django.conf import settings
from django.db import models


class WebApp(models.Model):
    """App web estático (HTML/JS/CSS) que a staff sobe como .zip e a plataforma serve em
    /apps/<slug>/, no MESMO domínio: o app usa o login do aluno (cookie) e grava os dados
    dele em WebAppState pela API /api/apps/<slug>/state.

    course: quem tem matrícula ativa nele acessa. None = qualquer aluno logado.
    PROTECT pra excluir curso não abrir o app pra todo mundo sem ninguém perceber."""

    slug = models.SlugField(max_length=60, unique=True)
    name = models.CharField(max_length=200)
    course = models.ForeignKey(
        'courses.Course', null=True, blank=True, on_delete=models.PROTECT, related_name='webapps'
    )
    is_active = models.BooleanField(default=True)
    file_count = models.PositiveIntegerField(default=0)
    total_size = models.PositiveBigIntegerField(default=0)
    uploaded_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def __str__(self) -> str:
        return f'{self.name} (/apps/{self.slug}/)'


class WebAppFile(models.Model):
    """Arquivo do app guardado no banco. Apps são pequenos (KBs a poucos MB) e assim a
    troca do zip é atômica (uma transação) e o serve não depende da latência do MinIO."""

    app = models.ForeignKey(WebApp, on_delete=models.CASCADE, related_name='files')
    path = models.CharField(max_length=500)
    content = models.BinaryField()
    content_type = models.CharField(max_length=120)
    size = models.PositiveIntegerField()
    etag = models.CharField(max_length=64)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['app', 'path'], name='uniq_webapp_file_path')]

    def __str__(self) -> str:
        return f'{self.app.slug}/{self.path}'


class WebAppState(models.Model):
    """Um documento JSON por (aluno, app). O app lê/grava inteiro; vale a última gravação."""

    app = models.ForeignKey(WebApp, on_delete=models.CASCADE, related_name='states')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='webapp_states')
    state = models.JSONField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['app', 'user'], name='uniq_webapp_state_user')]

    def __str__(self) -> str:
        return f'{self.app.slug} / user {self.user_id}'
