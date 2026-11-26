"""Ejecución en una fuente de una consulta ya validada. Siempre en solo lectura.

No depende de Django. La única entrada con SQL que viene de fuera es `execute`, y solo
acepta el resultado de `core.sql_validation.validate_sql`.

Spec: openspec/changes/core-access-foundation/specs/execution/spec.md
"""

from __future__ import annotations

import logging
import os
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field

import psycopg
import pymysql

from core.access import SourceAccess
from core.sql_validation import SourceDialect, ValidationResult, validate_sql

logger = logging.getLogger("glyph.execution")

DEFAULT_MAX_ATTEMPTS = 2
# Tope del tiempo de conexión: una fuente caída no debe retener la pregunta.
_CONNECT_TIMEOUT_SECONDS = 5
# Margen del corte en el cliente sobre el corte en la base (MySQL).
_CLIENT_TIMEOUT_MARGIN_SECONDS = 2

# Códigos de MySQL: tiempo máximo excedido, consulta interrumpida.
_MYSQL_TIMEOUT_CODES = {3024, 1317}
# Códigos del cliente MySQL: no conecta, servidor desconocido, conexión perdida.
_MYSQL_CONNECTION_CODES = {2002, 2003, 2005, 2006, 2013}
# Códigos de MySQL de acceso denegado (usuario, base).
_MYSQL_ACCESS_CODES = {1044, 1045}


@dataclass(frozen=True)
class SourceConnection:
    """Datos para conectarse a una fuente.

    La clave llega de una de dos formas: `password`, ya descifrada por quien arma la conexión
    (solo vive en memoria y no aparece en `repr`), o el nombre de su variable de entorno.
    """

    name: str
    dialect: SourceDialect
    host: str
    port: int
    database: str
    username: str
    password_env_var: str = ""
    timeout_seconds: int = 10
    max_rows: int = 200
    max_connections: int = 5
    password: str = field(default="", repr=False)


@dataclass(frozen=True)
class QueryResult:
    columns: tuple[str, ...]
    rows: tuple[tuple, ...]
    elapsed_ms: int

    @property
    def row_count(self) -> int:
        return len(self.rows)


# --- Errores ------------------------------------------------------------------------------


class ExecutionError(Exception):
    """Base de los errores de ejecución.

    `user_message` es lo único que puede llegar al usuario. El texto de la excepción es para
    registros y nunca contiene la clave.
    """

    user_message = "No pude consultar la información en este momento."


class NotValidated(ExecutionError):
    """Se intentó ejecutar algo que no es una validación aceptada. Es un defecto del código."""


class MissingCredential(ExecutionError):
    def __init__(self, source: str, variable: str) -> None:
        super().__init__(
            f"Falta la variable de entorno {variable} con la clave de la fuente '{source}'."
            if variable
            else f"La fuente '{source}' no tiene clave guardada ni variable de entorno."
        )
        self.variable = variable


class UnreadableCredential(ExecutionError):
    """La clave guardada de la fuente no se pudo descifrar (falta la llave o es otra)."""


class SourceUnavailable(ExecutionError):
    pass


class SourceBusy(ExecutionError):
    user_message = "Hay muchas consultas en curso. Intenta de nuevo en un momento."


class QueryTimeout(ExecutionError):
    user_message = "La consulta tardó demasiado. Intenta con una pregunta más específica."


class QueryFailed(ExecutionError):
    """La base rechazó la consulta. `db_message` es para que el modelo la corrija, no para el
    usuario."""

    user_message = "No pude responder esa pregunta."

    def __init__(self, db_message: str) -> None:
        super().__init__(db_message)
        self.db_message = db_message


# --- Ejecución ----------------------------------------------------------------------------


def execute(
    validated: ValidationResult,
    source: SourceConnection,
    *,
    wait_seconds: float | None = None,
) -> QueryResult:
    """Ejecuta el SQL final de una validación aceptada y devuelve como mucho `max_rows` filas.

    `wait_seconds` es cuánto esperar un cupo si la fuente ya tiene su máximo de conexiones
    (por defecto, el tiempo máximo de la fuente).
    """
    if not isinstance(validated, ValidationResult) or not validated.accepted or not validated.sql:
        # Se comprueba antes de leer la clave o abrir conexión.
        raise NotValidated("Solo se ejecuta el resultado aceptado de validate_sql.")
    return _run(source, validated.sql, wait_seconds)


def read_schema(source: SourceConnection) -> dict[str, list[str]]:
    """Tablas y columnas de la base de la fuente, para registrarlas en Glyph.

    Usa una consulta fija escrita aquí, no SQL que venga de fuera, en la misma sesión de
    solo lectura. No pasa por el tope de filas.
    """
    result = _run(source, _SCHEMA_SQL[source.dialect.sqlglot_name], None, limit=None)
    schema: dict[str, list[str]] = {}
    for table, column in result.rows:
        schema.setdefault(str(table), []).append(str(column))
    return schema


def check_connection(source: SourceConnection) -> int:
    """Comprueba que la fuente responde con una consulta fija. Devuelve los milisegundos."""
    return _run(source, "SELECT 1", wait_seconds=1, limit=1).elapsed_ms


_SCHEMA_SQL = {
    "postgres": (
        "SELECT table_name, column_name FROM information_schema.columns "
        "WHERE table_schema = current_schema() ORDER BY table_name, ordinal_position"
    ),
    "mysql": (
        "SELECT table_name, column_name FROM information_schema.columns "
        "WHERE table_schema = DATABASE() ORDER BY table_name, ordinal_position"
    ),
}

_UNLIMITED = object()


def _run(
    source: SourceConnection,
    sql: str,
    wait_seconds: float | None,
    limit: int | None | object = _UNLIMITED,
) -> QueryResult:
    row_limit = source.max_rows if limit is _UNLIMITED else limit
    password = _password(source)
    driver = _run_postgres if source.dialect is SourceDialect.POSTGRES else _run_mysql
    with _slot(source, wait_seconds):
        started = time.monotonic()
        try:
            columns, rows = driver(source, password, sql, row_limit)
        except ExecutionError as error:
            logger.warning("Fuente '%s': %s: %s", source.name, type(error).__name__, error)
            raise
        elapsed_ms = int((time.monotonic() - started) * 1000)
    return QueryResult(tuple(columns), tuple(tuple(row) for row in rows), elapsed_ms)


def _password(source: SourceConnection) -> str:
    if source.password:
        return source.password
    password = os.environ.get(source.password_env_var) if source.password_env_var else None
    if not password:
        raise MissingCredential(source.name, source.password_env_var)
    return password


def _safe_text(error: Exception, password: str) -> str:
    """Texto del error del controlador, sin la clave aunque el controlador la incluyera."""
    return " ".join(str(error).replace(password, "***").split())


# --- Cupo de conexiones por fuente ---------------------------------------------------------

_slots: dict[tuple[str, int], threading.BoundedSemaphore] = {}
_slots_lock = threading.Lock()


@contextmanager
def _slot(source: SourceConnection, wait_seconds: float | None) -> Iterator[None]:
    """Reserva una de las `max_connections` conexiones de la fuente. Cada fuente tiene su cupo."""
    key = (source.name, source.max_connections)
    with _slots_lock:
        semaphore = _slots.setdefault(key, threading.BoundedSemaphore(source.max_connections))
    wait = source.timeout_seconds if wait_seconds is None else wait_seconds
    if not semaphore.acquire(timeout=wait):
        raise SourceBusy(f"La fuente '{source.name}' ya tiene {source.max_connections} en curso.")
    try:
        yield
    finally:
        semaphore.release()


# --- PostgreSQL ---------------------------------------------------------------------------


def _run_postgres(
    source: SourceConnection, password: str, sql: str, limit: int | None
) -> tuple[list[str], list[tuple]]:
    timeout_ms = source.timeout_seconds * 1000
    try:
        connection = psycopg.connect(
            host=source.host,
            port=source.port,
            dbname=source.database,
            user=source.username,
            password=password,
            connect_timeout=min(_CONNECT_TIMEOUT_SECONDS, source.timeout_seconds),
            application_name="glyph",
            # La sesión nace en solo lectura y con el tiempo máximo ya puesto.
            options=f"-c default_transaction_read_only=on -c statement_timeout={timeout_ms}",
        )
    except psycopg.Error as error:
        raise SourceUnavailable(_safe_text(error, password)) from None
    try:
        connection.read_only = True
        with connection.cursor() as cursor:
            cursor.execute(sql)
            rows = cursor.fetchall() if limit is None else cursor.fetchmany(limit)
            columns = [column.name for column in cursor.description or []]
        return columns, rows
    except psycopg.errors.QueryCanceled:
        raise QueryTimeout(f"Superó los {source.timeout_seconds} s.") from None
    except psycopg.OperationalError as error:
        raise SourceUnavailable(_safe_text(error, password)) from None
    except psycopg.Error as error:
        message = error.diag.message_primary or _safe_text(error, password)
        raise QueryFailed(message) from None
    finally:
        connection.close()


# --- MySQL --------------------------------------------------------------------------------


def _run_mysql(
    source: SourceConnection, password: str, sql: str, limit: int | None
) -> tuple[list[str], list[tuple]]:
    try:
        connection = pymysql.connect(
            host=source.host,
            port=source.port,
            database=source.database,
            user=source.username,
            password=password,
            charset="utf8mb4",
            connect_timeout=min(_CONNECT_TIMEOUT_SECONDS, source.timeout_seconds),
            # Corte en el cliente por si el de la base no llegara a aplicarse.
            read_timeout=source.timeout_seconds + _CLIENT_TIMEOUT_MARGIN_SECONDS,
            write_timeout=source.timeout_seconds + _CLIENT_TIMEOUT_MARGIN_SECONDS,
            autocommit=False,
            # Sin CLIENT.MULTI_STATEMENTS: el servidor no acepta varias sentencias juntas.
            client_flag=0,
        )
    except pymysql.MySQLError as error:
        raise SourceUnavailable(_safe_text(error, password)) from None
    try:
        with connection.cursor() as cursor:
            cursor.execute("SET SESSION TRANSACTION READ ONLY")
            cursor.execute("SET SESSION MAX_EXECUTION_TIME = %s", (source.timeout_seconds * 1000,))
            cursor.execute("START TRANSACTION READ ONLY")
            cursor.execute(sql)
            rows = cursor.fetchall() if limit is None else cursor.fetchmany(limit)
            columns = [column[0] for column in cursor.description or []]
        return columns, list(rows)
    except pymysql.MySQLError as error:
        code = error.args[0] if error.args else None
        if code in _MYSQL_TIMEOUT_CODES or (code == 2013 and "timed out" in str(error).lower()):
            raise QueryTimeout(f"Superó los {source.timeout_seconds} s.") from None
        if code in _MYSQL_CONNECTION_CODES or code in _MYSQL_ACCESS_CODES:
            raise SourceUnavailable(_safe_text(error, password)) from None
        message = str(error.args[1]) if len(error.args) > 1 else _safe_text(error, password)
        raise QueryFailed(message) from None
    except TimeoutError:
        raise QueryTimeout(f"Superó los {source.timeout_seconds} s.") from None
    finally:
        # Si el corte fue en el cliente, la conexión se cierra sin despedirse y el servidor
        # termina la consulta al notarlo.
        with suppress(Exception):
            connection.close()


# --- Flujo: generar, validar, ejecutar, corregir -------------------------------------------


@dataclass(frozen=True)
class Attempt:
    """Un intento del flujo, para la auditoría."""

    sql: str
    validation: ValidationResult
    error: str | None = None


@dataclass(frozen=True)
class QueryOutcome:
    """`result` si hubo respuesta; si no, `user_message` es lo que se le dice al usuario."""

    result: QueryResult | None
    attempts: tuple[Attempt, ...]
    user_message: str | None = None


def run_query(
    generate: Callable[[str | None], str],
    access: SourceAccess,
    source: SourceConnection,
    *,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
) -> QueryOutcome:
    """Pide el SQL, lo valida con el permiso efectivo y lo ejecuta; si falla, deja corregir.

    `generate` recibe `None` la primera vez y, en los reintentos, el motivo del fallo anterior
    (rechazo de la validación o error de la base). Cada versión se valida antes de ejecutarse.
    Un fallo que no se arregla cambiando el SQL (fuente caída, tiempo agotado) corta el flujo.
    """
    if access.source != source.name:
        raise ValueError("El permiso y la conexión son de fuentes distintas.")

    attempts: list[Attempt] = []
    feedback: str | None = None
    for _ in range(max_attempts):
        sql = generate(feedback)
        validation = validate_sql(sql, access.allowed, access.dialect, access.max_rows)
        if not validation.accepted:
            feedback = validation.reason
            attempts.append(Attempt(sql, validation, validation.reason))
            continue
        try:
            result = execute(validation, source)
        except QueryFailed as error:
            feedback = error.db_message
            attempts.append(Attempt(sql, validation, error.db_message))
            continue
        except ExecutionError as error:
            attempts.append(Attempt(sql, validation, str(error)))
            return QueryOutcome(None, tuple(attempts), error.user_message)
        attempts.append(Attempt(sql, validation))
        return QueryOutcome(result, tuple(attempts))

    return QueryOutcome(None, tuple(attempts), QueryFailed.user_message)
