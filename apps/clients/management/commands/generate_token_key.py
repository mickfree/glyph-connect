from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Genera la clave privada con la que Glyph firma los tokens de chat."

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            help="Reemplaza la clave existente. Invalida todos los tokens ya emitidos.",
        )

    def handle(self, *args, **options):
        path = Path(settings.TOKEN_PRIVATE_KEY_FILE)
        if path.exists() and not options["force"]:
            raise CommandError(f"Ya existe una clave en {path}. Usa --force para reemplazarla.")

        pem = Ed25519PrivateKey.generate().private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(pem)
        self.stdout.write(self.style.SUCCESS(f"Clave generada en {path}. No la subas a git."))
