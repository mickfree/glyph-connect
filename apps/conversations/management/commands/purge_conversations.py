"""Borra las conversaciones sin actividad desde hace más de los días indicados.

Se programa como tarea periódica (por ejemplo, una vez al día). Por defecto usa
GLYPH_CONVERSATION_DAYS (30). La auditoría tiene su propia retención: ver purge_audit.
"""

from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.conversations.models import Conversation


class Command(BaseCommand):
    help = "Elimina las conversaciones sin actividad desde hace más de los días indicados."

    def add_arguments(self, parser):
        parser.add_argument("--older-than-days", type=int, default=settings.GLYPH_CONVERSATION_DAYS)
        parser.add_argument(
            "--dry-run", action="store_true", help="Contar lo que se eliminaría, sin borrar."
        )

    def handle(self, *args, **options):
        days = options["older_than_days"]
        if days < 1:
            raise CommandError("--older-than-days debe ser 1 o más.")
        cutoff = timezone.now() - timedelta(days=days)
        stale = Conversation.objects.filter(updated_at__lt=cutoff)
        count = stale.count()
        if options["dry_run"]:
            self.stdout.write(
                f"Se eliminarían {count} conversaciones sin actividad desde {cutoff:%Y-%m-%d}."
            )
            return
        stale.delete()
        self.stdout.write(
            self.style.SUCCESS(
                f"Eliminadas {count} conversaciones sin actividad desde {cutoff:%Y-%m-%d}."
            )
        )
