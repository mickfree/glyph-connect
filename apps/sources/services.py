"""Operaciones sobre las fuentes que usan tanto el panel como los comandos."""

from dataclasses import dataclass, field

from django.db import transaction

from core.execution import read_schema

from .models import DataSource, SourceColumn, SourceTable


@dataclass
class SyncResult:
    tables_read: int = 0
    new_tables: int = 0
    new_columns: int = 0
    # Registrado en Glyph y ausente en la fuente. Se avisa; no se borra.
    missing: list[str] = field(default_factory=list)


def sync_schema(source: DataSource, prefix: str = "", *, dry_run: bool = False) -> SyncResult:
    """Registra las tablas y columnas que existen en la fuente. Nunca borra ni da acceso.

    Lanza `core.execution.ExecutionError` si no se puede leer la fuente.
    """
    schema = read_schema(source.connection())
    schema = {table: cols for table, cols in schema.items() if table.startswith(prefix)}
    registered = {table.name: table for table in source.tables.prefetch_related("columns")}
    result = SyncResult(
        tables_read=len(schema),
        new_tables=sum(1 for name in schema if name not in registered),
    )

    with transaction.atomic():
        for name, columns in schema.items():
            table = registered.get(name)
            known = {column.name for column in table.columns.all()} if table else set()
            to_add = [column for column in columns if column not in known]
            result.new_columns += len(to_add)
            result.missing += [f"{name}.{column}" for column in sorted(known - set(columns))]
            if dry_run:
                continue
            if table is None:
                table = SourceTable.objects.create(source=source, name=name)
            SourceColumn.objects.bulk_create(
                SourceColumn(table=table, name=column) for column in to_add
            )

    # Borrar lo que ya no está quitaría permisos: solo se informa.
    if not prefix:
        result.missing += sorted(set(registered) - set(schema))
    return result
