"""Validación del SQL generado por el modelo, antes de ejecutarlo en una fuente.

Es la barrera que no depende de que el modelo se comporte bien. Es una función pura: no se
conecta a ninguna base ni a la red. Ante cualquier duda o error interno, rechaza.

Spec: openspec/changes/core-access-foundation/specs/sql-validation/spec.md
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import Enum

import sqlglot
from sqlglot import exp
from sqlglot.optimizer.normalize_identifiers import normalize_identifiers
from sqlglot.optimizer.qualify import qualify
from sqlglot.optimizer.scope import Scope, traverse_scope

DEFAULT_MAX_ROWS = 200


class SourceDialect(Enum):
    """Motor y versión de la fuente. Decide cómo se analiza y se emite el SQL."""

    POSTGRES = "postgres"
    MYSQL_57 = "mysql57"
    MYSQL_8 = "mysql8"

    @property
    def sqlglot_name(self) -> str:
        return "postgres" if self is SourceDialect.POSTGRES else "mysql"

    @property
    def label(self) -> str:
        return {"postgres": "PostgreSQL", "mysql57": "MySQL 5.7", "mysql8": "MySQL 8"}[self.value]


@dataclass(frozen=True)
class AllowedSchema:
    """Permiso efectivo de un mensaje: tablas visibles y, por tabla, columnas visibles."""

    tables: Mapping[str, frozenset[str]]

    @classmethod
    def of(cls, tables: Mapping[str, Iterable[str]]) -> AllowedSchema:
        return cls({name: frozenset(columns) for name, columns in tables.items()})


@dataclass(frozen=True)
class ValidationResult:
    """Si `accepted` es True, `sql` es lo único que se puede ejecutar."""

    accepted: bool
    sql: str | None = None
    rule: str | None = None
    reason: str | None = None


class _Rejected(Exception):
    def __init__(self, rule: str, reason: str) -> None:
        super().__init__(reason)
        self.rule = rule
        self.reason = reason


def _node_types(*names: str) -> tuple[type[exp.Expression], ...]:
    # Se resuelven por nombre para tolerar que una versión de sqlglot no tenga alguno.
    return tuple(t for t in (getattr(exp, name, None) for name in names) if t is not None)


# Cualquiera de estos nodos, en cualquier parte del árbol, significa que la sentencia escribe,
# bloquea filas o cambia la sesión.
_WRITE_NODES = _node_types(
    "Insert", "Update", "Delete", "Merge", "Create", "Drop", "Alter", "TruncateTable",
    "Command", "Into", "Lock", "Set", "Use", "Copy", "LoadData", "Transaction", "Commit",
    "Rollback", "Grant", "Revoke", "Pragma", "Analyze",
)  # fmt: skip

_SYSTEM_VARIABLE_NODES = _node_types("SessionParameter", "Parameter")

_SYSTEM_SCHEMAS = frozenset(
    {"information_schema", "performance_schema", "mysql", "sys", "pg_catalog", "pg_toast"}
)

# Funciones que leen archivos, abren conexiones, retrasan la ejecución, ejecutan SQL arbitrario
# o exponen datos del servidor. Es una lista de negación: el usuario de solo lectura de la
# fuente sigue siendo necesario como segunda barrera.
_FORBIDDEN_FUNCTIONS = frozenset(
    {
        "LOAD_FILE", "SLEEP", "BENCHMARK", "GET_LOCK", "RELEASE_LOCK", "RELEASE_ALL_LOCKS",
        "IS_FREE_LOCK", "IS_USED_LOCK", "MASTER_POS_WAIT", "CONNECTION_ID",
        "QUERY_TO_XML", "QUERY_TO_XML_AND_XMLSCHEMA", "QUERY_TO_XMLSCHEMA", "TABLE_TO_XML",
        "SCHEMA_TO_XML", "DATABASE_TO_XML", "CURSOR_TO_XML", "SET_CONFIG", "CURRENT_SETTING",
        "NEXTVAL", "SETVAL", "CURRVAL", "LASTVAL", "TXID_CURRENT",
        "CURRENT_USER", "SESSION_USER", "SYSTEM_USER", "USER", "CURRENT_ROLE",
        "VERSION", "CURRENT_VERSION", "DATABASE", "SCHEMA", "CURRENT_DATABASE",
        "CURRENT_SCHEMA", "CURRENT_SCHEMAS", "CURRENT_CATALOG",
        "INET_SERVER_ADDR", "INET_SERVER_PORT", "INET_CLIENT_ADDR", "INET_CLIENT_PORT",
    }
)  # fmt: skip
_FORBIDDEN_FUNCTION_PREFIXES = ("PG_", "DBLINK", "LO_")


def validate_sql(
    sql: str,
    allowed: AllowedSchema,
    dialect: SourceDialect,
    max_rows: int = DEFAULT_MAX_ROWS,
) -> ValidationResult:
    """Comprueba que `sql` sea una lectura sobre tablas y columnas permitidas para el rol.

    Devuelve el SQL final (calificado, sin asteriscos y con tope de filas) o el motivo del
    rechazo. El motivo solo nombra tablas y columnas que la propia consulta ya nombró.
    """
    try:
        return ValidationResult(accepted=True, sql=_validate(sql, allowed, dialect, max_rows))
    except _Rejected as rejection:
        return ValidationResult(accepted=False, rule=rejection.rule, reason=rejection.reason)
    except Exception:  # noqa: BLE001 - ante un fallo inesperado se rechaza, nunca se ejecuta
        return ValidationResult(
            accepted=False,
            rule="not_analyzable",
            reason="La consulta no se pudo analizar con seguridad.",
        )


def _validate(sql: str, allowed: AllowedSchema, dialect: SourceDialect, max_rows: int) -> str:
    tree = _parse_single_statement(sql, dialect)
    _check_read_only(tree)
    _check_supported_syntax(tree, dialect)
    _check_functions(tree)

    tree = normalize_identifiers(tree, dialect=dialect.sqlglot_name)
    _check_tables(tree, allowed)
    # Las columnas se revisan dos veces: antes de calificar (las que ya traen tabla) y después
    # (las que sqlglot atribuyó a una tabla y las que salen de expandir un asterisco).
    _check_columns(tree, allowed, qualified=False)

    tree = qualify(
        tree,
        dialect=dialect.sqlglot_name,
        # Orden fijo: un conjunto no lo tiene, y `SELECT *` cambiaría de columnas entre arranques.
        schema={t: dict.fromkeys(sorted(cols), "text") for t, cols in allowed.tables.items()},
        expand_stars=True,
        validate_qualify_columns=False,
        quote_identifiers=False,
        identify=False,
    )
    _check_tables(tree, allowed)
    _check_columns(tree, allowed, qualified=True)
    _check_no_star_left(tree)

    _apply_row_cap(tree, max_rows)
    # comments=False: en MySQL un comentario /*! ... */ se ejecuta.
    return tree.sql(dialect=dialect.sqlglot_name, comments=False)


def _parse_single_statement(sql: str, dialect: SourceDialect) -> exp.Expression:
    if not sql or not sql.strip():
        raise _Rejected("not_parseable", "La consulta está vacía.")
    try:
        statements = [s for s in sqlglot.parse(sql, read=dialect.sqlglot_name) if s is not None]
    except sqlglot.errors.SqlglotError as error:
        raise _Rejected(
            "not_parseable", f"La consulta no es SQL válido en {dialect.label}."
        ) from error

    if not statements:
        raise _Rejected("not_parseable", "La consulta está vacía.")
    if len(statements) > 1:
        raise _Rejected("multiple_statements", "Solo se admite una sentencia por consulta.")

    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.SetOperation)):
        raise _Rejected("not_select", "Solo se admiten consultas SELECT.")
    return tree


def _check_read_only(tree: exp.Expression) -> None:
    if next(tree.find_all(*_WRITE_NODES), None) is not None:
        raise _Rejected(
            "write_operation",
            "La consulta escribe, bloquea filas o cambia la sesión; solo se admite lectura.",
        )


def _check_supported_syntax(tree: exp.Expression, dialect: SourceDialect) -> None:
    if dialect is not SourceDialect.MYSQL_57:
        return
    unsupported = {
        exp.With: "expresiones de tabla comunes (WITH)",
        exp.Window: "funciones de ventana (OVER)",
        exp.Intersect: "INTERSECT",
        exp.Except: "EXCEPT",
    }
    for node_type, name in unsupported.items():
        if tree.find(node_type) is not None:
            raise _Rejected(
                "unsupported_syntax",
                f"MySQL 5.7 no soporta {name}. Reescribe la consulta con subconsultas o JOIN.",
            )


def _check_functions(tree: exp.Expression) -> None:
    if next(tree.find_all(*_SYSTEM_VARIABLE_NODES), None) is not None:
        raise _Rejected("forbidden_function", "No se admiten variables del sistema.")

    for function in tree.find_all(exp.Func):
        name = function.name if isinstance(function, exp.Anonymous) else function.sql_name()
        name = name.upper()
        if name in _FORBIDDEN_FUNCTIONS or name.startswith(_FORBIDDEN_FUNCTION_PREFIXES):
            raise _Rejected("forbidden_function", f"La función {name} no está permitida.")


def _find_source(scope: Scope, alias: str) -> exp.Table | Scope | None:
    """Busca a qué apunta un alias, también en las consultas externas (correlacionadas).

    Devuelve la tabla real, la consulta derivada (subconsulta o CTE) o None si el alias no existe.
    """
    current: Scope | None = scope
    while current is not None:
        if alias in current.sources:
            return current.sources[alias]
        current = current.parent
    return None


def _check_tables(tree: exp.Expression, allowed: AllowedSchema) -> None:
    resolved: set[int] = set()

    for scope in traverse_scope(tree):
        for table in scope.tables:
            resolved.add(id(table))
            # Una referencia a un CTE o a una subconsulta no es una tabla de la fuente.
            if isinstance(scope.sources.get(table.alias_or_name), Scope):
                continue
            _check_one_table(table, allowed)

    # Toda tabla del árbol tiene que haberse visto en alguna consulta; si no, no se sabe qué es.
    for table in tree.find_all(exp.Table):
        if id(table) not in resolved:
            raise _Rejected("table_not_allowed", "La consulta usa una tabla que no se pudo ubicar.")


def _check_one_table(table: exp.Table, allowed: AllowedSchema) -> None:
    if not isinstance(table.this, exp.Identifier):
        raise _Rejected("table_not_allowed", "No se admiten funciones como origen de datos.")

    schema_name = table.db or table.catalog
    if schema_name:
        if schema_name.lower() in _SYSTEM_SCHEMAS:
            raise _Rejected("system_schema", f"No se admiten esquemas del sistema ({schema_name}).")
        raise _Rejected(
            "cross_database",
            f"No se admiten tablas de otra base o esquema ({schema_name}.{table.name}).",
        )

    if table.name not in allowed.tables:
        raise _Rejected("table_not_allowed", f"La tabla {table.name} no está permitida.")


def _check_columns(tree: exp.Expression, allowed: AllowedSchema, *, qualified: bool) -> None:
    seen: set[int] = set()

    for scope in traverse_scope(tree):
        # Se recorren todas las columnas de la consulta con find_all, no con scope.columns:
        # esa propiedad omite las columnas sin tabla de HAVING y ORDER BY.
        for column in scope.find_all(exp.Column):
            seen.add(id(column))
            if isinstance(column.this, exp.Star):
                continue
            if column.table:
                _check_qualified_column(scope, column, allowed)
            elif qualified and not _is_output_alias(scope, column):
                _reject_unresolved_column(scope, column, allowed)

    if qualified:
        for column in tree.find_all(exp.Column):
            if id(column) not in seen:
                raise _Rejected(
                    "column_not_allowed",
                    f"La columna {column.name} no se pudo atribuir a ninguna tabla.",
                )


def _is_output_alias(scope: Scope, column: exp.Column) -> bool:
    """Un nombre sin tabla solo se acepta en el ORDER BY de la consulta, si es un alias de salida.

    En ORDER BY el alias de salida tiene prioridad sobre las columnas de las tablas, tanto en
    PostgreSQL como en MySQL, y la expresión del alias ya se revisó en la lista de selección.
    En cualquier otra cláusula un nombre sin resolver se rechaza.
    """
    order = column.find_ancestor(exp.Order, exp.Select, exp.Window)
    return (
        isinstance(order, exp.Order)
        and order.parent is scope.expression
        and column.name in getattr(scope.expression, "named_selects", ())
    )


def _check_qualified_column(scope: Scope, column: exp.Column, allowed: AllowedSchema) -> None:
    source = _find_source(scope, column.table)
    if source is None:
        raise _Rejected(
            "column_not_allowed",
            f"La columna {column.table}.{column.name} usa una tabla que no está en la consulta.",
        )
    if isinstance(source, Scope):
        # Columna de una subconsulta o CTE: es derivada y se revisa dentro de esa consulta.
        return
    if column.name not in allowed.tables.get(source.name, frozenset()):
        raise _Rejected(
            "column_not_allowed",
            f"La columna {source.name}.{column.name} no está permitida.",
        )


def _reject_unresolved_column(scope: Scope, column: exp.Column, allowed: AllowedSchema) -> None:
    """Una columna sin tabla que sqlglot no pudo atribuir: o es ambigua, o no está permitida."""
    owners = 0
    current: Scope | None = scope
    while current is not None:
        for source in current.sources.values():
            if isinstance(source, exp.Table) and column.name in allowed.tables.get(
                source.name, frozenset()
            ):
                owners += 1
        current = current.parent

    if owners > 1:
        raise _Rejected(
            "ambiguous_column",
            f"La columna {column.name} es ambigua: indica de qué tabla es.",
        )
    raise _Rejected("column_not_allowed", f"La columna {column.name} no está permitida.")


def _check_no_star_left(tree: exp.Expression) -> None:
    for star in tree.find_all(exp.Star):
        if not isinstance(star.parent, exp.Count):
            raise _Rejected(
                "column_not_allowed",
                "No se pudo expandir el asterisco: enumera las columnas que necesitas.",
            )


def _apply_row_cap(tree: exp.Expression, max_rows: int) -> None:
    current = tree.args.get("limit")
    count_node = None
    if isinstance(current, exp.Limit):
        count_node = current.expression
    elif isinstance(current, exp.Fetch):
        count_node = current.args.get("count")

    count = None
    if isinstance(count_node, exp.Literal) and not count_node.is_string:
        try:
            count = int(count_node.this)
        except ValueError:
            count = None

    if count is None or count < 0 or count > max_rows:
        tree.set("limit", exp.Limit(expression=exp.Literal.number(max_rows)))
