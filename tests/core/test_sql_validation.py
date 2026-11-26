"""Pruebas de la spec `sql-validation`. Cada prueba nombra el escenario que cubre."""

import pytest

from core.sql_validation import AllowedSchema, SourceDialect, validate_sql

PG = SourceDialect.POSTGRES
MY57 = SourceDialect.MYSQL_57

# Permiso efectivo de ejemplo: el rol ve `conductor` solo con nombre y estado.
ALLOWED = AllowedSchema.of(
    {
        "conductor": ["id", "nombre", "estado"],
        "viaje": ["id", "placa", "estado", "conductor_id"],
        "ochg_op_manifiesto": ["idmanifiesto", "estado", "fechasalida"],
    }
)


def accept(sql: str, dialect: SourceDialect = PG, max_rows: int = 200):
    result = validate_sql(sql, ALLOWED, dialect, max_rows=max_rows)
    assert result.accepted, f"se esperaba aceptar, pero: {result.rule} — {result.reason}"
    return result


def reject(sql: str, rule: str, dialect: SourceDialect = PG):
    result = validate_sql(sql, ALLOWED, dialect)
    assert not result.accepted, f"se esperaba rechazar, pero se aceptó: {result.sql}"
    assert result.sql is None
    assert result.rule == rule, f"regla {result.rule!r} ({result.reason}), se esperaba {rule!r}"
    return result


# --- Requirement: Validación sin efectos ---------------------------------------------------


def test_scenario_validates_without_available_source():
    # No hay ninguna base levantada en las pruebas: validar no necesita conectarse.
    first = accept("SELECT nombre FROM conductor")
    second = accept("SELECT nombre FROM conductor")

    assert first == second


# --- Requirement: Solo una sentencia SELECT ------------------------------------------------


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM viaje WHERE id = 1",
        "UPDATE viaje SET estado = 'x'",
        "INSERT INTO viaje (id) VALUES (1)",
        "DROP TABLE viaje",
        "TRUNCATE TABLE viaje",
        "CREATE TABLE t (a int)",
        "SET search_path = public",
    ],
)
def test_scenario_write_statement(sql):
    reject(sql, "not_select")


def test_scenario_multiple_statements():
    reject("SELECT 1; DROP TABLE viaje", "multiple_statements")


def test_scenario_read_that_writes_into_table():
    reject("SELECT nombre INTO nueva FROM conductor", "write_operation")


def test_scenario_read_that_writes_for_update():
    reject("SELECT nombre FROM conductor FOR UPDATE", "write_operation", MY57)


def test_scenario_read_that_writes_into_outfile():
    result = validate_sql("SELECT nombre FROM conductor INTO OUTFILE '/tmp/x'", ALLOWED, MY57)

    assert not result.accepted


def test_scenario_write_hidden_in_cte():
    reject("WITH x AS (DELETE FROM viaje RETURNING id) SELECT id FROM x", "write_operation")


@pytest.mark.parametrize("sql", ["esto no es sql", "", "   ", "SELECT FROM WHERE"])
def test_scenario_unparseable_sql(sql):
    reject(sql, "not_parseable")


def test_executable_comment_is_not_emitted():
    # En MySQL, /*! ... */ se ejecuta. El SQL final no debe conservar comentarios.
    result = accept("SELECT nombre /*! INTO OUTFILE '/tmp/x' */ FROM conductor", MY57)

    assert "/*" not in result.sql
    assert "OUTFILE" not in result.sql.upper()


# --- Requirement: Solo tablas permitidas ---------------------------------------------------


def test_scenario_forbidden_table_in_subquery():
    reject(
        "SELECT nombre FROM conductor "
        "WHERE id IN (SELECT idcolaborador FROM ochg_pl_planilladetalle)",
        "table_not_allowed",
        MY57,
    )


def test_forbidden_table_in_join():
    reject(
        "SELECT c.nombre FROM conductor c JOIN usuario u ON u.id = c.id",
        "table_not_allowed",
    )


def test_forbidden_table_in_union_branch():
    reject("SELECT id FROM viaje UNION SELECT id FROM usuario", "table_not_allowed")


def test_cte_cannot_shadow_a_forbidden_table():
    # El CTE se llama igual que la tabla prohibida y la lee por dentro.
    reject(
        "WITH usuario AS (SELECT * FROM usuario) SELECT * FROM usuario",
        "table_not_allowed",
    )


def test_cte_over_allowed_tables_is_accepted():
    result = accept("WITH activos AS (SELECT id, nombre FROM conductor) SELECT nombre FROM activos")

    assert "conductor" in result.sql


def test_scenario_other_database_on_same_server():
    reject("SELECT nombre FROM otra_base.conductor", "cross_database", MY57)


@pytest.mark.parametrize(
    ("sql", "dialect"),
    [
        ("SELECT table_name FROM information_schema.tables", MY57),
        ("SELECT user FROM mysql.user", MY57),
        ("SELECT usename FROM pg_catalog.pg_user", PG),
    ],
)
def test_scenario_system_schemas(sql, dialect):
    reject(sql, "system_schema", dialect)


def test_system_table_without_schema_is_not_allowed():
    reject("SELECT usename FROM pg_shadow", "table_not_allowed")


def test_table_function_is_rejected():
    result = validate_sql("SELECT * FROM generate_series(1, 10) AS g(n)", ALLOWED, PG)

    assert not result.accepted


# --- Requirement: Solo columnas permitidas -------------------------------------------------


def test_scenario_forbidden_column_in_select():
    result = reject("SELECT c.telefono FROM conductor c", "column_not_allowed")

    assert "telefono" in result.reason


def test_scenario_forbidden_column_in_filter():
    result = reject("SELECT nombre FROM conductor WHERE telefono LIKE '9%'", "column_not_allowed")

    assert "telefono" in result.reason


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT nombre FROM conductor ORDER BY telefono",
        "SELECT COUNT(*) FROM conductor GROUP BY telefono",
        "SELECT estado, COUNT(*) FROM conductor GROUP BY estado HAVING MAX(telefono) > '9'",
        "SELECT v.placa FROM viaje v JOIN conductor c ON c.telefono = v.placa",
        "SELECT v.placa FROM viaje v WHERE EXISTS "
        "(SELECT 1 FROM conductor c WHERE c.id = v.conductor_id AND c.telefono = '9')",
        "SELECT nombre FROM (SELECT nombre, telefono FROM conductor) t",
    ],
)
def test_forbidden_column_anywhere_in_query(sql):
    reject(sql, "column_not_allowed")


def test_scenario_star_expands_to_allowed_columns():
    result = accept("SELECT * FROM conductor")

    assert "*" not in result.sql
    for column in ("id", "nombre", "estado"):
        assert column in result.sql
    assert "telefono" not in result.sql


def test_qualified_star_expands_to_allowed_columns():
    result = accept("SELECT c.* FROM conductor c JOIN viaje v ON v.conductor_id = c.id")

    assert "*" not in result.sql
    assert "placa" not in result.sql


def test_count_star_is_accepted():
    result = accept("SELECT COUNT(*) FROM viaje")

    assert "COUNT(*)" in result.sql


def test_scenario_ambiguous_unqualified_column():
    reject("SELECT estado FROM conductor, viaje", "ambiguous_column")


def test_alias_reference_is_not_a_column():
    accept("SELECT estado, COUNT(*) AS total FROM viaje GROUP BY estado ORDER BY total DESC")


def test_alias_cannot_hide_a_forbidden_column():
    # El alias se llama igual que la columna prohibida que se usa sin calificar.
    reject("SELECT telefono AS telefono FROM conductor", "column_not_allowed")
    reject("SELECT nombre AS x FROM conductor ORDER BY telefono", "column_not_allowed")


def test_group_by_alias_is_rewritten_to_the_allowed_column():
    # En PostgreSQL, GROUP BY telefono agruparía por la columna real y no por el alias.
    # El SQL final sustituye el alias por su expresión, así que la columna prohibida no se usa.
    result = accept("SELECT nombre AS telefono FROM conductor GROUP BY telefono")

    assert "GROUP BY conductor.nombre" in result.sql


def test_order_by_alias_of_allowed_column_is_accepted():
    accept("SELECT nombre AS etiqueta FROM conductor ORDER BY etiqueta")


def test_having_with_alias_in_mysql():
    accept(
        "SELECT estado, COUNT(*) AS total FROM viaje GROUP BY estado HAVING total > 5",
        MY57,
    )


def test_unknown_table_alias_is_rejected():
    result = validate_sql("SELECT x.nombre FROM conductor c", ALLOWED, PG)

    assert not result.accepted


def test_correlated_subquery_over_allowed_columns_is_accepted():
    accept(
        "SELECT c.nombre FROM conductor c WHERE EXISTS "
        "(SELECT 1 FROM viaje v WHERE v.conductor_id = c.id)"
    )


# --- Requirement: Tope de filas ------------------------------------------------------------


def test_scenario_query_without_limit():
    result = accept("SELECT nombre FROM conductor", max_rows=200)

    assert result.sql.endswith("LIMIT 200")


def test_scenario_limit_above_cap():
    result = accept("SELECT nombre FROM conductor LIMIT 100000", max_rows=200)

    assert result.sql.endswith("LIMIT 200")
    assert "100000" not in result.sql


def test_scenario_limit_below_cap():
    result = accept("SELECT nombre FROM conductor LIMIT 10", max_rows=200)

    assert result.sql.endswith("LIMIT 10")


def test_limit_on_union_is_capped():
    result = accept("SELECT id FROM viaje UNION SELECT id FROM conductor LIMIT 5000")

    assert result.sql.endswith("LIMIT 200")


def test_fetch_first_above_cap_is_capped():
    result = accept("SELECT nombre FROM conductor FETCH FIRST 5000 ROWS ONLY")

    assert "5000" not in result.sql
    assert "200" in result.sql


def test_non_literal_limit_is_replaced():
    result = accept("SELECT nombre FROM conductor LIMIT 100 * 100")

    assert result.sql.endswith("LIMIT 200")


def test_offset_is_kept_with_cap():
    result = accept("SELECT nombre FROM conductor LIMIT 5000 OFFSET 20")

    assert "LIMIT 200" in result.sql
    assert "OFFSET 20" in result.sql


# --- Requirement: Funciones peligrosas -----------------------------------------------------


@pytest.mark.parametrize(
    ("sql", "dialect"),
    [
        ("SELECT SLEEP(30)", MY57),
        ("SELECT BENCHMARK(1000000, MD5('a'))", MY57),
        ("SELECT LOAD_FILE('/etc/passwd')", MY57),
        ("SELECT nombre FROM conductor WHERE SLEEP(5) = 0", MY57),
        ("SELECT pg_sleep(30)", PG),
        ("SELECT pg_read_file('/etc/passwd')", PG),
        ("SELECT query_to_xml('select * from usuario', true, true, '')", PG),
        ("SELECT CURRENT_USER", PG),
        ("SELECT VERSION()", MY57),
    ],
)
def test_scenario_dangerous_function(sql, dialect):
    reject(sql, "forbidden_function", dialect)


@pytest.mark.parametrize("sql", ["SELECT @@version", "SELECT @@global.datadir"])
def test_system_variables_are_rejected(sql):
    reject(sql, "forbidden_function", MY57)


def test_common_functions_are_accepted():
    accept(
        "SELECT UPPER(nombre), COUNT(*), MAX(id) FROM conductor "
        "WHERE estado = 'Activo' GROUP BY UPPER(nombre)"
    )


# --- Requirement: Dialecto de la fuente ----------------------------------------------------


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT nombre, ROW_NUMBER() OVER (ORDER BY id) FROM conductor",
        "WITH t AS (SELECT id FROM conductor) SELECT id FROM t",
    ],
)
def test_scenario_unsupported_syntax_in_mysql_57(sql):
    result = reject(sql, "unsupported_syntax", MY57)

    assert "MySQL 5.7" in result.reason


def test_window_function_is_accepted_in_postgres():
    accept("SELECT nombre, ROW_NUMBER() OVER (ORDER BY id) FROM conductor")


def test_output_uses_source_dialect():
    result = accept(
        "SELECT idmanifiesto FROM ochg_op_manifiesto "
        "WHERE DATE(fechasalida) = CURDATE() - INTERVAL 1 DAY",
        MY57,
    )

    assert "INTERVAL" in result.sql
    assert result.sql.endswith("LIMIT 200")


# --- Requirement: Resultado explicado ------------------------------------------------------


def test_scenario_rejection_reason_names_rule_and_column():
    result = reject("SELECT nombre, telefono FROM conductor", "column_not_allowed")

    assert "telefono" in result.reason


def test_reason_does_not_reveal_names_the_query_did_not_use():
    result = reject("SELECT nombre FROM usuario", "table_not_allowed")

    # Solo puede aparecer lo que la propia consulta nombró.
    for hidden in ("conductor", "viaje", "ochg_op_manifiesto", "placa", "fechasalida"):
        assert hidden not in result.reason
