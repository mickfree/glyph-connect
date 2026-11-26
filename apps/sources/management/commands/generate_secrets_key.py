"""Genera una llave para cifrar las claves de las fuentes."""

from django.core.management.base import BaseCommand

from core import secrets


class Command(BaseCommand):
    help = (
        f"Imprime una llave nueva para {secrets.KEY_VARIABLE}. No la guarda en ningún lado: "
        "hay que copiarla al entorno y respaldarla."
    )

    def handle(self, *args, **options):
        self.stdout.write(secrets.generate_key())
        self.stderr.write(
            f"Ponla en {secrets.KEY_VARIABLE} y respáldala fuera de la base. Si se pierde, hay "
            "que volver a escribir la clave de cada fuente."
        )
