"""Arma lo que el flujo de chat necesita de cada fuente que un rol puede usar."""

import logging

from django.conf import settings

from apps.permissions.effective import effective_permission
from core.catalog import EMPTY, CatalogError, check_catalog, load_catalog
from core.pipeline import SourceContext

from .models import DataSource

logger = logging.getLogger("glyph.catalog")


def source_contexts(client_slug: str, role_name: str) -> dict[str, SourceContext]:
    """Permiso efectivo, conexión y catálogo de cada fuente de ese rol. Vacío si no ve nada."""
    accesses = effective_permission(client_slug, role_name)
    sources = {
        source.name: source
        for source in DataSource.objects.filter(name__in=accesses).prefetch_related(
            "tables__columns"
        )
    }
    contexts = {}
    for name, access in accesses.items():
        source = sources[name]
        try:
            catalog, broken = source_catalog(source), False
        except CatalogError as error:
            # Un catálogo inválido no se usa a medias: las preguntas a esa fuente fallan.
            logger.error("Catálogo de '%s' inválido: %s", name, error)
            catalog, broken = EMPTY, True
        contexts[name] = SourceContext(
            access=access, connect=source.connection, catalog=catalog, catalog_broken=broken
        )
    return contexts


def source_catalog(source: DataSource):
    """Carga el catálogo de la fuente y lo comprueba contra sus tablas registradas."""
    catalog = load_catalog(settings.GLYPH_CATALOG_DIR / source.name)
    registered = {
        table.name: [column.name for column in table.columns.all()] for table in source.tables.all()
    }
    problems = check_catalog(catalog, registered, source.dialect)
    if problems:
        raise CatalogError(problems)
    return catalog
