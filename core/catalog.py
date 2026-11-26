"""Catálogo: el conocimiento de negocio de cada fuente que el modelo necesita para escribir SQL.

Describe; no autoriza. Antes de cada llamada a un modelo se filtra con el permiso efectivo, y lo
que el rol no puede ver no sale de aquí. No depende de Django.

Formato de un archivo (uno por dominio, en `catalog/<fuente>/<dominio>.yaml`):

    tables:
      viaje:
        description: Un viaje programado de una unidad por una ruta.
        reviewed: true
        synonyms: [manifiesto, servicio]
        columns:
          estado:
            description: Estado del viaje.
            values: {1: programado, 2: en ruta}
        relations:
          - {column: ruta_id, to: ruta.id}
    examples:
      - question: ¿Cuántos viajes salieron hoy?
        sql: SELECT count(*) FROM viaje WHERE fecha = CURRENT_DATE

Spec: openspec/changes/chat-pipeline/specs/catalog/spec.md
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from core.access import SourceAccess
from core.sql_validation import AllowedSchema, SourceDialect, validate_sql

# Cuántas tablas y ejemplos recibe, como mucho, el modelo que escribe el SQL.
MAX_TABLES = 8
MAX_EXAMPLES = 3


class CatalogError(Exception):
    """El catálogo de una fuente no se puede usar. `problems` dice por qué, uno por línea."""

    def __init__(self, problems: Iterable[str]) -> None:
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


@dataclass(frozen=True)
class ColumnDoc:
    name: str
    description: str = ""
    # Significado de cada código, como texto: (("1", "programado"), ("2", "en ruta")).
    values: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class Relation:
    column: str
    to_table: str
    to_column: str


@dataclass(frozen=True)
class TableDoc:
    name: str
    description: str = ""
    synonyms: tuple[str, ...] = ()
    columns: Mapping[str, ColumnDoc] = field(default_factory=dict)
    relations: tuple[Relation, ...] = ()
    reviewed: bool = False


@dataclass(frozen=True)
class Example:
    question: str
    sql: str


@dataclass(frozen=True)
class Catalog:
    tables: Mapping[str, TableDoc] = field(default_factory=dict)
    examples: tuple[Example, ...] = ()


EMPTY = Catalog()


# --- Carga --------------------------------------------------------------------------------


def load_catalog(directory: Path) -> Catalog:
    """Une todos los dominios (`*.yaml`) de la carpeta de una fuente. Sin carpeta, vacío."""
    if not directory.is_dir():
        return EMPTY
    tables: dict[str, TableDoc] = {}
    examples: list[Example] = []
    problems: list[str] = []
    for file in sorted(directory.glob("*.yaml")):
        try:
            data = yaml.safe_load(file.read_text(encoding="utf-8")) or {}
            domain = parse_catalog(data)
        except (yaml.YAMLError, CatalogError, TypeError, ValueError, AttributeError) as error:
            problems.append(f"{file.name}: {error}")
            continue
        for name in domain.tables:
            if name in tables:
                problems.append(f"{file.name}: la tabla '{name}' ya está en otro dominio.")
        tables.update(domain.tables)
        examples.extend(domain.examples)
    if problems:
        raise CatalogError(problems)
    return Catalog(tables, tuple(examples))


def parse_catalog(data: Mapping[str, Any]) -> Catalog:
    tables = {}
    for name, raw in (data.get("tables") or {}).items():
        raw = raw or {}
        columns = {}
        for column, info in (raw.get("columns") or {}).items():
            # Se admite la forma corta `columna: descripción`.
            info = {"description": info} if isinstance(info, str) else (info or {})
            columns[str(column)] = ColumnDoc(
                name=str(column),
                description=str(info.get("description") or "").strip(),
                values=tuple((str(k), str(v)) for k, v in (info.get("values") or {}).items()),
            )
        relations = []
        for relation in raw.get("relations") or []:
            to_table, _, to_column = str(relation["to"]).partition(".")
            if not to_column:
                raise CatalogError([f"{name}: la relación '{relation['to']}' debe ser tabla.col"])
            relations.append(Relation(str(relation["column"]), to_table, to_column))
        tables[str(name)] = TableDoc(
            name=str(name),
            description=str(raw.get("description") or "").strip(),
            synonyms=tuple(str(s) for s in raw.get("synonyms") or []),
            columns=columns,
            relations=tuple(relations),
            reviewed=bool(raw.get("reviewed", False)),
        )
    examples = tuple(
        Example(str(item["question"]).strip(), str(item["sql"]).strip())
        for item in data.get("examples") or []
    )
    return Catalog(tables, examples)


def check_catalog(
    catalog: Catalog, registered: Mapping[str, Iterable[str]], dialect: SourceDialect
) -> list[str]:
    """Problemas del catálogo frente a las tablas y columnas registradas de la fuente.

    Los ejemplos deben pasar la validación de SQL con un permiso que incluya todo lo registrado.
    """
    known = {table: set(columns) for table, columns in registered.items()}
    problems: list[str] = []
    for table in catalog.tables.values():
        if table.name not in known:
            problems.append(f"La tabla '{table.name}' no está registrada en la fuente.")
            continue
        for column in table.columns:
            if column not in known[table.name]:
                problems.append(f"La columna '{table.name}.{column}' no está registrada.")
        for relation in table.relations:
            if relation.column not in known[table.name]:
                problems.append(f"Relación de '{table.name}': no existe '{relation.column}'.")
            if relation.to_column not in known.get(relation.to_table, set()):
                problems.append(
                    f"Relación de '{table.name}': no existe "
                    f"'{relation.to_table}.{relation.to_column}'."
                )
    everything = AllowedSchema.of(known)
    for example in catalog.examples:
        result = validate_sql(example.sql, everything, dialect)
        if not result.accepted:
            problems.append(f"Ejemplo «{example.question}»: {result.reason}")
    return problems


# --- Filtrado con el permiso --------------------------------------------------------------


def filter_catalog(catalog: Catalog, access: SourceAccess) -> Catalog:
    """Deja solo lo que el permiso efectivo permite ver: tablas, columnas, relaciones y ejemplos."""
    allowed = access.allowed.tables
    tables = {}
    for name, table in catalog.tables.items():
        if name not in allowed:
            continue
        tables[name] = TableDoc(
            name=name,
            description=table.description,
            synonyms=table.synonyms,
            columns={c: doc for c, doc in table.columns.items() if c in allowed[name]},
            relations=tuple(
                r
                for r in table.relations
                if r.column in allowed[name] and r.to_column in allowed.get(r.to_table, ())
            ),
            reviewed=table.reviewed,
        )
    # Un ejemplo solo sirve si su consulta es válida para este rol.
    examples = tuple(
        example
        for example in catalog.examples
        if validate_sql(example.sql, access.allowed, access.dialect, access.max_rows).accepted
    )
    return Catalog(tables, examples)


# --- Texto para el modelo -----------------------------------------------------------------
# Todo lo que sigue recibe un catálogo ya filtrado. Las tablas y columnas salen del permiso, no
# del catálogo: lo que el permiso no incluye no puede aparecer.


def table_index(access: SourceAccess, catalog: Catalog) -> str:
    """Una línea por tabla permitida, para elegir cuáles sirven a una pregunta."""
    lines = []
    for name in sorted(access.allowed.tables):
        doc = catalog.tables.get(name)
        line = f"- {name}"
        if doc and doc.description:
            line += f": {doc.description}"
        if doc and doc.synonyms:
            line += f" (también: {', '.join(doc.synonyms)})"
        lines.append(line)
    return "\n".join(lines)


def describe_tables(access: SourceAccess, catalog: Catalog, tables: Iterable[str]) -> str:
    """Tablas elegidas con sus columnas permitidas, significados de códigos y relaciones."""
    chosen = [name for name in tables if name in access.allowed.tables]
    blocks = []
    for name in chosen:
        doc = catalog.tables.get(name)
        lines = [f"Tabla {name}" + (f": {doc.description}" if doc and doc.description else "")]
        for column in sorted(access.allowed.tables[name]):
            column_doc = doc.columns.get(column) if doc else None
            line = f"  - {column}"
            if column_doc and column_doc.description:
                line += f": {column_doc.description}"
            if column_doc and column_doc.values:
                line += " Valores: " + ", ".join(f"{k} = {v}" for k, v in column_doc.values) + "."
            lines.append(line)
        for relation in doc.relations if doc else ():
            if relation.to_table in chosen:
                lines.append(
                    f"  Relación: {name}.{relation.column} → "
                    f"{relation.to_table}.{relation.to_column}"
                )
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def similar_examples(catalog: Catalog, question: str, limit: int = MAX_EXAMPLES) -> list[Example]:
    """Los ejemplos que comparten más palabras con la pregunta."""
    words = _words(question)
    scored = [(len(words & _words(example.question)), example) for example in catalog.examples]
    scored = [item for item in scored if item[0] > 0]
    scored.sort(key=lambda item: item[0], reverse=True)
    return [example for _, example in scored[:limit]]


def _words(text: str) -> set[str]:
    return {word for word in re.findall(r"[a-záéíóúñü0-9]+", text.lower()) if len(word) > 3}
