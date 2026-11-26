"""Cálculo del permiso efectivo: fuentes del cliente ∩ tablas y columnas del rol.

Spec: openspec/changes/core-access-foundation/specs/permissions/spec.md
"""

from collections import defaultdict

from apps.clients.models import Client
from apps.sources.models import DataSource
from core.access import SourceAccess
from core.sql_validation import AllowedSchema

from .models import TablePermission


def effective_permission(client_slug: str, role_name: str) -> dict[str, SourceAccess]:
    """Devuelve, por nombre de fuente, lo que ese rol de ese cliente puede leer.

    Se consulta la base en cada llamada, sin caché: un cambio en el admin aplica a la
    siguiente pregunta. Todo lo que no esté concedido de forma explícita queda fuera.
    """
    client = Client.objects.filter(slug=client_slug, is_active=True).first()
    if client is None:
        return {}

    # Solo cuentan las fuentes activas que el cliente tiene asignadas, aunque el rol
    # conserve permisos marcados sobre tablas de otras.
    sources = {source.id: source for source in client.sources.filter(is_active=True)}
    if not sources:
        return {}

    permissions = (
        TablePermission.objects.filter(
            role__client=client,
            role__name=role_name,
            table__source_id__in=sources,
        )
        .select_related("table")
        .prefetch_related("columns", "table__columns")
    )

    tables_by_source: dict[int, dict[str, frozenset[str]]] = defaultdict(dict)
    for permission in permissions:
        table = permission.table
        if permission.all_columns:
            columns = {column.name for column in table.columns.all()}
        else:
            # Se descartan columnas de otra tabla que pudieran haberse asociado por error.
            columns = {c.name for c in permission.columns.all() if c.table_id == table.id}
        # Una tabla sin columnas visibles no se expone: ni su nombre ni su número de filas.
        if columns:
            tables_by_source[table.source_id][table.name] = frozenset(columns)

    return {
        sources[source_id].name: _source_access(sources[source_id], tables)
        for source_id, tables in tables_by_source.items()
    }


def _source_access(source: DataSource, tables: dict[str, frozenset[str]]) -> SourceAccess:
    return SourceAccess(
        source=source.name,
        dialect=source.dialect,
        max_rows=source.max_rows,
        timeout_seconds=source.timeout_seconds,
        allowed=AllowedSchema(tables),
    )
