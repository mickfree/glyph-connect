"""Registra en Glyph las tablas y columnas que existen en una fuente."""

from django.core.management.base import BaseCommand, CommandError

from apps.sources.models import DataSource
from apps.sources.services import sync_schema
from core.execution import ExecutionError


class Command(BaseCommand):
    help = (
        "Lee las tablas y columnas de una fuente y las registra. Registrar no da acceso: "
        "los permisos se siguen marcando por rol. Nunca borra lo ya registrado."
    )

    def add_arguments(self, parser):
        parser.add_argument("source", help="Nombre de la fuente, por ejemplo: extranet.")
        parser.add_argument(
            "--prefix",
            default="",
            help="Registrar solo las tablas cuyo nombre empieza así, por ejemplo: ochg_.",
        )
        parser.add_argument(
            "--dry-run", action="store_true", help="Mostrar lo que se haría, sin guardar."
        )

    def handle(self, *args, **options):
        source = DataSource.objects.filter(name=options["source"]).first()
        if source is None:
            raise CommandError(f"No existe la fuente '{options['source']}'.")
        try:
            result = sync_schema(source, options["prefix"], dry_run=options["dry_run"])
        except ExecutionError as error:
            raise CommandError(str(error)) from None

        verb = "Se registrarían" if options["dry_run"] else "Registradas"
        self.stdout.write(
            self.style.SUCCESS(
                f"{verb} {result.new_tables} tablas y {result.new_columns} columnas nuevas "
                f"de '{source.name}' ({result.tables_read} tablas leídas)."
            )
        )
        if result.missing:
            self.stdout.write(
                self.style.WARNING(
                    "Registrado en Glyph pero ya no está en la fuente: " + ", ".join(result.missing)
                )
            )
