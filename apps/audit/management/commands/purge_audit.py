"""Política de retención: la única forma de eliminar registros de auditoría."""

from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.audit.models import QuestionLog, TokenExchangeFailure


class Command(BaseCommand):
    help = "Elimina los registros de auditoría con más antigüedad que los días indicados."

    def add_arguments(self, parser):
        parser.add_argument("--older-than-days", type=int, required=True)
        parser.add_argument(
            "--dry-run", action="store_true", help="Contar lo que se eliminaría, sin borrar."
        )

    def handle(self, *args, **options):
        days = options["older_than_days"]
        if days < 1:
            raise CommandError("--older-than-days debe ser 1 o más.")
        cutoff = timezone.now() - timedelta(days=days)

        questions = QuestionLog.objects.filter(created_at__lt=cutoff)
        exchanges = TokenExchangeFailure.objects.filter(created_at__lt=cutoff)
        counts = f"{questions.count()} preguntas y {exchanges.count()} canjes fallidos"
        if options["dry_run"]:
            self.stdout.write(f"Se eliminarían {counts} anteriores a {cutoff:%Y-%m-%d}.")
            return
        # El borrado en bloque no pasa por `delete()` de cada registro, que está bloqueado.
        questions.delete()
        exchanges.delete()
        self.stdout.write(
            self.style.SUCCESS(f"Eliminados {counts} anteriores a {cutoff:%Y-%m-%d}.")
        )
