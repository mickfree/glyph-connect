"""Pruebas de la spec `execution` contra un PostgreSQL y un MySQL 5.7 reales, en contenedor.

Necesitan `docker compose up -d` (servicios `postgres` y `mysql-test`). Las pruebas fabrican
a mano algunos `ValidationResult` para comprobar las barreras de la ejecución por separado de
las de la validación.
"""

import logging
import os
import threading
import time
from dataclasses import replace

import psycopg
import pymysql
import pytest

from core.access import SourceAccess
from core.execution import (
    MissingCredential,
    NotValidated,
    QueryFailed,
    QueryTimeout,
    SourceBusy,
    SourceConnection,
    SourceUnavailable,
    execute,
    read_schema,
    run_query,
)
from core.sql_validation import AllowedSchema, SourceDialect, ValidationResult, validate_sql

PASSWORD_VAR = "GLYPH_TEST_SOURCE_PASSWORD"
PASSWORD = "glyph"
TEST_DATABASE = "glyph_source_test"

POSTGRES = SourceConnection(
    name="pg-test",
    dialect=SourceDialect.POSTGRES,
    host=os.environ.get("GLYPH_TEST_POSTGRES_HOST", "127.0.0.1"),
    port=int(os.environ.get("GLYPH_TEST_POSTGRES_PORT", "5440")),
    database=TEST_DATABASE,
    username="glyph",
    password_env_var=PASSWORD_VAR,
)
MYSQL = SourceConnection(
    name="mysql-test",
    dialect=SourceDialect.MYSQL_57,
    host=os.environ.get("GLYPH_TEST_MYSQL_HOST", "127.0.0.1"),
    port=int(os.environ.get("GLYPH_TEST_MYSQL_PORT", "3341")),
    database=TEST_DATABASE,
    username="root",
    password_env_var=PASSWORD_VAR,
)

ALLOWED = AllowedSchema.of({"conductor": ["id", "nombre"], "numeros": ["n"]})

_SETUP = [
    "DROP TABLE IF EXISTS conductor",
    "DROP TABLE IF EXISTS numeros",
    "CREATE TABLE conductor (id INT PRIMARY KEY, nombre VARCHAR(50), telefono VARCHAR(20))",
    "CREATE TABLE numeros (n INT PRIMARY KEY)",
    "INSERT INTO conductor VALUES (1, 'Ana', '900000001'), (2, 'Luis', '900000002'),"
    " (3, 'Rosa', '900000003')",
    "INSERT INTO numeros VALUES " + ", ".join(f"({n})" for n in range(300)),
]


@pytest.fixture(scope="session")
def postgres_source():
    try:
        admin = psycopg.connect(
            host=POSTGRES.host, port=POSTGRES.port, dbname="postgres",
            user=POSTGRES.username, password=PASSWORD, autocommit=True, connect_timeout=5,
        )  # fmt: skip
    except psycopg.Error as error:
        pytest.fail(f"Falta el PostgreSQL local (docker compose up -d): {error}")
    with admin:
        exists = admin.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (TEST_DATABASE,)
        ).fetchone()
        if not exists:
            admin.execute(f"CREATE DATABASE {TEST_DATABASE}")
    with psycopg.connect(
        host=POSTGRES.host, port=POSTGRES.port, dbname=TEST_DATABASE,
        user=POSTGRES.username, password=PASSWORD, autocommit=True,
    ) as connection:  # fmt: skip
        for statement in _SETUP:
            connection.execute(statement)
    return POSTGRES


@pytest.fixture(scope="session")
def mysql_source():
    try:
        connection = pymysql.connect(
            host=MYSQL.host, port=MYSQL.port, database=TEST_DATABASE,
            user=MYSQL.username, password=PASSWORD, autocommit=True, connect_timeout=5,
        )  # fmt: skip
    except pymysql.MySQLError as error:
        pytest.fail(f"Falta el MySQL 5.7 local (docker compose up -d): {error}")
    with connection, connection.cursor() as cursor:
        for statement in _SETUP:
            cursor.execute(statement)
    return MYSQL


@pytest.fixture(params=["postgres", "mysql"])
def source(request, postgres_source, mysql_source):
    return postgres_source if request.param == "postgres" else mysql_source


@pytest.fixture(autouse=True)
def source_password(monkeypatch):
    monkeypatch.setenv(PASSWORD_VAR, PASSWORD)


@pytest.fixture
def no_connections(monkeypatch):
    """Hace fallar la prueba si se abre cualquier conexión a una fuente."""

    def forbidden(*args, **kwargs):
        raise AssertionError("No debía abrirse ninguna conexión")

    monkeypatch.setattr(psycopg, "connect", forbidden)
    monkeypatch.setattr(pymysql, "connect", forbidden)


def forged(sql: str) -> ValidationResult:
    """Simula un SQL que, por un defecto, hubiera superado la validación."""
    return ValidationResult(accepted=True, sql=sql)


def validated(sql: str, source: SourceConnection, max_rows: int = 200) -> ValidationResult:
    result = validate_sql(sql, ALLOWED, source.dialect, max_rows)
    assert result.accepted, result.reason
    return result


def count_conductores(source: SourceConnection) -> int:
    return execute(forged("SELECT COUNT(*) FROM conductor"), source).rows[0][0]


def slow_sql(source: SourceConnection, seconds: float) -> str:
    if source.dialect is SourceDialect.POSTGRES:
        return f"SELECT pg_sleep({seconds})"
    # En MySQL 5.7 un SLEEP suelto se interrumpe sin error; por fila sí corta la consulta.
    return "SELECT SLEEP(1) FROM numeros"


# --- Requirement: Solo se ejecuta lo validado ----------------------------------------------


def test_scenario_rejected_query_opens_no_connection(no_connections):
    rejected = validate_sql("DELETE FROM conductor", ALLOWED, SourceDialect.POSTGRES)
    assert not rejected.accepted

    with pytest.raises(NotValidated):
        execute(rejected, POSTGRES)


@pytest.mark.parametrize("not_a_validation", ["SELECT 1", None, ValidationResult(True, None)])
def test_loose_sql_is_not_executed(no_connections, not_a_validation):
    with pytest.raises(NotValidated):
        execute(not_a_validation, POSTGRES)


def test_scenario_final_sql_is_executed(source):
    # La consulta del modelo no tiene tope ni columnas explícitas; la validada sí.
    result = execute(validated("SELECT * FROM conductor ORDER BY id", source, max_rows=2), source)

    assert result.columns == ("id", "nombre")
    assert result.rows == ((1, "Ana"), (2, "Luis"))
    assert result.row_count == 2


# --- Requirement: Solo lectura -------------------------------------------------------------


def test_scenario_session_is_read_only(source):
    sql = (
        "SHOW transaction_read_only"
        if source.dialect is SourceDialect.POSTGRES
        else "SELECT @@session.tx_read_only"
    )

    assert execute(forged(sql), source).rows[0][0] in ("on", 1)


@pytest.mark.parametrize(
    "write",
    [
        "INSERT INTO conductor VALUES (9, 'Intruso', '1')",
        "UPDATE conductor SET nombre = 'X'",
        "DELETE FROM conductor",
        "DROP TABLE conductor",
    ],
)
def test_scenario_write_reaching_the_database_is_rejected(source, write):
    # El usuario de estas pruebas tiene permiso de escritura: lo que lo impide es la sesión.
    with pytest.raises(QueryFailed):
        execute(forged(write), source)

    assert count_conductores(source) == 3


# --- Requirement: Límite de tiempo y de filas ----------------------------------------------


def test_rows_never_exceed_the_source_cap(source):
    # Aunque el SQL llegara sin tope, la ejecución no lee más filas que el máximo.
    result = execute(forged("SELECT n FROM numeros"), replace(source, max_rows=50))

    assert result.row_count == 50


def test_scenario_slow_query_is_cancelled(source):
    slow = replace(source, timeout_seconds=1)
    started = time.monotonic()

    with pytest.raises(QueryTimeout) as raised:
        execute(forged(slow_sql(slow, 10)), slow)

    assert time.monotonic() - started < 4
    assert "tardó demasiado" in raised.value.user_message
    # La conexión quedó liberada: la fuente sigue respondiendo y no queda la consulta viva.
    assert count_conductores(source) == 3
    running = (
        "SELECT COUNT(*) FROM pg_stat_activity WHERE query LIKE '%pg_sleep(10)%'"
        " AND pid <> pg_backend_pid()"
        if source.dialect is SourceDialect.POSTGRES
        else "SELECT COUNT(*) FROM information_schema.processlist"
        " WHERE info LIKE '%SLEEP(1) FROM numeros%' AND id <> CONNECTION_ID()"
    )
    assert execute(forged(running), source).rows[0][0] == 0


def test_scenario_slow_queries_do_not_exceed_max_connections(postgres_source):
    limited = replace(postgres_source, name="pg-limited", max_connections=2)
    # Cada consulta cuenta cuántas de las suyas hay abiertas a la vez, y tarda un poco.
    sql = (
        "SELECT COUNT(*), pg_sleep(0.3) FROM pg_stat_activity"
        " WHERE application_name = 'glyph' AND datname = current_database()"
        " AND query LIKE '%pg_sleep(0.3)%'"
    )
    seen: list[int] = []

    def worker():
        seen.append(execute(forged(sql), limited).rows[0][0])

    threads = [threading.Thread(target=worker) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(seen) == 6  # las que no tenían cupo esperaron y terminaron
    assert max(seen) <= 2


def test_busy_source_fails_with_a_clear_message(postgres_source):
    single = replace(postgres_source, name="pg-single", max_connections=1)
    holder = threading.Thread(target=execute, args=(forged("SELECT pg_sleep(1)"), single))
    holder.start()
    time.sleep(0.3)

    with pytest.raises(SourceBusy) as raised:
        execute(forged("SELECT 1"), single, wait_seconds=0.1)
    holder.join()

    assert "muchas consultas" in raised.value.user_message
    assert execute(forged("SELECT 1"), single).rows == ((1,),)


# --- Requirement: Credenciales fuera de la base --------------------------------------------


def test_scenario_missing_variable(monkeypatch, no_connections):
    monkeypatch.delenv(PASSWORD_VAR)
    monkeypatch.setenv("OTRA_FUENTE_PASSWORD", "secreto-de-otra")

    with pytest.raises(MissingCredential) as raised:
        execute(forged("SELECT 1"), POSTGRES)

    assert PASSWORD_VAR in str(raised.value)
    assert "secreto-de-otra" not in str(raised.value)


def test_scenario_stored_password_needs_no_variable(source, monkeypatch):
    monkeypatch.delenv(PASSWORD_VAR)
    stored = replace(source, password_env_var="", password=PASSWORD)

    assert execute(forged("SELECT 1"), stored).rows == ((1,),)


def test_scenario_source_without_any_password(no_connections):
    bare = replace(POSTGRES, password_env_var="")

    with pytest.raises(MissingCredential) as raised:
        execute(forged("SELECT 1"), bare)

    assert "no tiene clave" in str(raised.value)


def test_scenario_password_is_not_in_the_connection_text():
    stored = replace(POSTGRES, password="clave-Sup3rSecreta")

    assert "clave-Sup3rSecreta" not in repr(stored)
    assert "clave-Sup3rSecreta" not in str(stored)


@pytest.mark.parametrize("problem", ["closed_port", "wrong_password"])
def test_scenario_connection_error_does_not_leak_the_password(source, problem, monkeypatch, caplog):
    secret = "clave-Sup3rSecreta"
    monkeypatch.setenv(PASSWORD_VAR, secret)
    broken = replace(source, port=1) if problem == "closed_port" else source
    if problem == "wrong_password" and source.dialect is SourceDialect.POSTGRES:
        # El PostgreSQL local confía en las conexiones locales; se fuerza con otro usuario.
        broken = replace(source, username="usuario_que_no_existe")

    with caplog.at_level(logging.DEBUG), pytest.raises(SourceUnavailable) as raised:
        execute(forged("SELECT 1"), broken)

    assert secret not in str(raised.value)
    assert secret not in caplog.text
    assert secret not in raised.value.user_message
    assert caplog.text  # el fallo sí queda registrado


# --- Requirement: Errores de la base -------------------------------------------------------


def test_database_error_keeps_its_message_for_the_model(source):
    with pytest.raises(QueryFailed) as raised:
        execute(forged("SELECT edad FROM conductor"), source)

    assert "edad" in raised.value.db_message
    assert "edad" not in raised.value.user_message


def access_for(source: SourceConnection, tables: dict[str, list[str]]) -> SourceAccess:
    return SourceAccess(
        source=source.name,
        dialect=source.dialect,
        max_rows=source.max_rows,
        timeout_seconds=source.timeout_seconds,
        allowed=AllowedSchema.of(tables),
    )


def scripted(*answers: str):
    """Hace de modelo: devuelve las consultas en orden y guarda lo que recibió."""
    received: list[str | None] = []
    pending = list(answers)

    def generate(feedback: str | None) -> str:
        received.append(feedback)
        return pending.pop(0)

    generate.received = received
    return generate


def test_scenario_correction_after_an_error(source):
    # El permiso incluye `edad`, registrada por error: la columna no existe en la base.
    access = access_for(source, {"conductor": ["id", "nombre", "edad"]})
    model = scripted("SELECT edad FROM conductor", "SELECT nombre FROM conductor ORDER BY id")

    outcome = run_query(model, access, source)

    assert outcome.result.rows == (("Ana",), ("Luis",), ("Rosa",))
    assert model.received[0] is None and "edad" in model.received[1]
    assert len(outcome.attempts) == 2
    # La versión corregida pasó por la validación: lleva el tope de filas que esta añade.
    assert outcome.attempts[1].validation.accepted
    assert "LIMIT 200" in outcome.attempts[1].validation.sql


def test_correction_that_breaks_the_permission_is_not_executed(source):
    access = access_for(source, {"conductor": ["id", "nombre", "edad"]})
    model = scripted("SELECT edad FROM conductor", "SELECT telefono FROM conductor")

    outcome = run_query(model, access, source)

    assert outcome.result is None
    assert outcome.attempts[1].validation.rule == "column_not_allowed"


def test_scenario_attempts_exhausted(source):
    access = access_for(source, {"conductor": ["id", "nombre", "edad"]})
    model = scripted(*["SELECT edad FROM conductor"] * 3)

    outcome = run_query(model, access, source)

    assert outcome.result is None
    assert len(outcome.attempts) == 2  # no hay un tercer intento
    assert outcome.user_message == "No pude responder esa pregunta."
    assert "edad" not in outcome.user_message


def test_failure_that_sql_cannot_fix_is_not_retried(source):
    down = replace(source, port=1)
    model = scripted("SELECT nombre FROM conductor", "SELECT nombre FROM conductor")

    outcome = run_query(model, access_for(down, {"conductor": ["nombre"]}), down)

    assert outcome.result is None
    assert len(outcome.attempts) == 1
    assert outcome.user_message == SourceUnavailable.user_message


def test_permission_and_connection_must_be_the_same_source(no_connections):
    access = access_for(replace(POSTGRES, name="otra"), {"conductor": ["nombre"]})

    with pytest.raises(ValueError, match="fuentes distintas"):
        run_query(scripted("SELECT nombre FROM conductor"), access, POSTGRES)


# --- Requirement: Fuentes independientes ---------------------------------------------------


def test_scenario_one_source_down(postgres_source, mysql_source):
    down = replace(mysql_source, name="extranet-caida", port=1)

    with pytest.raises(SourceUnavailable):
        execute(forged("SELECT 1"), down)

    assert count_conductores(postgres_source) == 3


def test_a_saturated_source_does_not_block_another(postgres_source, mysql_source):
    single = replace(postgres_source, name="pg-saturada", max_connections=1)
    holder = threading.Thread(target=execute, args=(forged("SELECT pg_sleep(1)"), single))
    holder.start()
    time.sleep(0.3)

    started = time.monotonic()
    assert count_conductores(mysql_source) == 3
    assert time.monotonic() - started < 0.8
    holder.join()


# --- Lectura del esquema -------------------------------------------------------------------


def test_read_schema_lists_tables_and_columns(source):
    schema = read_schema(source)

    assert schema["conductor"] == ["id", "nombre", "telefono"]
    assert schema["numeros"] == ["n"]
