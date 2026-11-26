"""Vuelve a cifrar las claves guardadas con la primera llave de GLYPH_SECRETS_KEY."""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.sources.models import DataSource
from core import secrets


class Command(BaseCommand):
    help = (
        "Para rotar la llave: pon la nueva primero y la anterior después en "
        f"{secrets.KEY_VARIABLE} (separadas por coma), corre este comando y quita la anterior."
    )

    def handle(self, *args, **options):
        keys = settings.GLYPH_SECRETS_KEYS
        sources = list(DataSource.objects.exclude(password_encrypted=""))
        try:
            # Primero se cifran todas: si una falla, no se guarda ninguna.
            for source in sources:
                source.password_encrypted = secrets.reencrypt(source.password_encrypted, keys)
        except secrets.SecretsError as error:
            raise CommandError(f"Fuente '{source.name}': {error}") from None
        DataSource.objects.bulk_update(sources, ["password_encrypted"])
        self.stdout.write(self.style.SUCCESS(f"Claves vueltas a cifrar: {len(sources)}."))
