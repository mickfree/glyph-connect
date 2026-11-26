"""Comprueba el catálogo de una fuente contra sus tablas y columnas registradas."""

from django.core.management.base import BaseCommand, CommandError

from apps.sources.contexts import source_catalog
from apps.sources.models import DataSource
from core.catalog import CatalogError


class Command(BaseCommand):
    help = "Valida los archivos de catalog/<fuente>/ (o de todas las fuentes, sin argumento)."

    def add_arguments(self, parser):
        parser.add_argument("source", nargs="?", help="Nombre de la fuente.")

    def handle(self, *args, **options):
        sources = DataSource.objects.prefetch_related("tables__columns")
        if options["source"]:
            sources = sources.filter(name=options["source"])
            if not sources:
                raise CommandError(f"No existe la fuente '{options['source']}'.")
        failed = False
        for source in sources:
            try:
                catalog = source_catalog(source)
            except CatalogError as error:
                failed = True
                self.stdout.write(self.style.ERROR(f"{source.name}: catálogo inválido"))
                for problem in error.problems:
                    self.stdout.write(f"  - {problem}")
                continue
            pending = [t.name for t in catalog.tables.values() if not t.reviewed]
            self.stdout.write(
                self.style.SUCCESS(
                    f"{source.name}: {len(catalog.tables)} tablas descritas, "
                    f"{len(catalog.examples)} ejemplos."
                )
            )
            if pending:
                self.stdout.write(
                    self.style.WARNING(f"  Sin revisar por una persona: {', '.join(pending)}")
                )
        if failed:
            raise CommandError("Hay catálogos inválidos.")
