"""Converte imagens já existentes (Course.image, Banner.image, User.avatar, Announcement.image) para WebP.

Salva o arquivo novo, atualiza a linha e só então apaga o objeto antigo do storage.
Pula se o WebP ficar maior que o original. Idempotente (ignora nomes que já terminam em .webp).

    uv run python manage.py convert_images_webp --dry-run
    uv run python manage.py convert_images_webp --model course
"""

import uuid

from accounts.models import User
from announcements.models import Announcement
from courses.models import Banner, Course
from django.core.management.base import BaseCommand

from core.utils.images import to_webp

# nome -> (queryset base, campo, max_width)
TARGETS = {
    'course': (Course.objects, 'image', 1280),
    'banner': (Banner.objects, 'image', 1920),
    'avatar': (User.objects, 'avatar', 512),
    'announcement': (Announcement.objects, 'image', 1600),
}


class Command(BaseCommand):
    help = 'Converte imagens existentes para WebP redimensionado.'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Só relatório; não escreve nada.')
        parser.add_argument('--model', choices=list(TARGETS), help='Limita a um modelo.')

    def handle(self, *args, **opts):
        dry = opts['dry_run']
        names = [opts['model']] if opts['model'] else list(TARGETS)
        stats = {'converted': 0, 'skipped': 0, 'failed': 0, 'before': 0, 'after': 0}

        for name in names:
            manager, field, max_width = TARGETS[name]
            qs = manager.exclude(**{f'{field}__isnull': True}).exclude(**{field: ''}).exclude(**{f'{field}__iendswith': '.webp'})
            for obj in qs.iterator():
                label = f'{name}#{obj.pk}'
                try:
                    self._convert(obj, field, max_width, label, dry, stats)
                except Exception as e:  # noqa: BLE001 - segue pro próximo item
                    stats['failed'] += 1
                    self.stderr.write(f'{label}: FALHOU ({e})')

        verb = 'seriam convertidas' if dry else 'convertidas'
        self.stdout.write(
            f"\nResumo{' (dry-run)' if dry else ''}: {stats['converted']} {verb}, {stats['skipped']} puladas, "
            f"{stats['failed']} falhas, bytes {stats['before']} → {stats['after']}"
        )

    def _convert(self, obj, field, max_width, label, dry, stats):
        ff = getattr(obj, field)
        old_name = ff.name
        old_size = ff.size
        with ff.open('rb') as f:
            webp = to_webp(f, max_width=max_width)
        new_size = webp.size

        if new_size >= old_size:
            stats['skipped'] += 1
            self.stdout.write(f'{label}: pulado (WebP {new_size} >= original {old_size}) {old_name}')
            return

        self.stdout.write(f'{label}: {old_name} {old_size} → {new_size} bytes')
        stats['converted'] += 1
        stats['before'] += old_size
        stats['after'] += new_size
        if dry:
            return

        storage = ff.storage
        ff.save(f'{uuid.uuid4().hex}.webp', webp, save=True)
        storage.delete(old_name)  # só depois da linha salva
