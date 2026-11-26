"""Pruebas del catálogo (spec `catalog`). No necesitan base de datos."""

import pytest

from core.access import SourceAccess
from core.catalog import (
    CatalogError,
    check_catalog,
    describe_tables,
    filter_catalog,
    load_catalog,
    parse_catalog,
    similar_examples,
    table_index,
)
from core.sql_validation import AllowedSchema, SourceDialect

REGISTERED = {
    "conductor": ["id", "nombre", "telefono", "estado", "unidad_id"],
    "unidad": ["id", "placa"],
    "sueldo": ["conductor_id", "monto"],
}

YAML = """
tables:
  conductor:
    description: Personas que manejan las unidades.
    reviewed: true
    synonyms: [chofer, piloto]
    columns:
      nombre: Nombre completo.
      telefono: Celular personal.
      estado:
        description: Situación del conductor.
        values: {1: activo, 2: de baja}
    relations:
      - {column: unidad_id, to: unidad.id}
      - {column: id, to: sueldo.conductor_id}
  unidad:
    description: Vehículos de la flota.
  sueldo:
    description: Pago mensual de cada conductor.
examples:
  - question: ¿Cuántos conductores activos hay?
    sql: SELECT count(*) FROM conductor WHERE estado = 1
  - question: ¿Cuál es el teléfono de cada conductor?
    sql: SELECT nombre, telefono FROM conductor
  - question: ¿Qué placa maneja cada conductor?
    sql: SELECT c.nombre, u.placa FROM conductor c JOIN unidad u ON u.id = c.unidad_id
"""


@pytest.fixture
def catalog(tmp_path):
    (tmp_path / "operaciones.yaml").write_text(YAML, encoding="utf-8")
    return load_catalog(tmp_path)


def access(tables: dict) -> SourceAccess:
    return SourceAccess(
        source="extranet",
        dialect=SourceDialect.POSTGRES,
        max_rows=200,
        timeout_seconds=10,
        allowed=AllowedSchema.of(tables),
    )


OPERADOR = access({"conductor": ["id", "nombre", "estado", "unidad_id"], "unidad": ["id", "placa"]})


# --- Requirement: Catálogo por fuente y por dominio ---------------------------------------


def test_scenario_status_code_meanings_reach_the_model(catalog):
    text = describe_tables(OPERADOR, filter_catalog(catalog, OPERADOR), ["conductor"])

    assert "estado: Situación del conductor. Valores: 1 = activo, 2 = de baja." in text


def test_scenario_colloquial_name_finds_the_table(catalog):
    index = table_index(OPERADOR, filter_catalog(catalog, OPERADOR))

    assert "conductor: Personas que manejan las unidades. (también: chofer, piloto)" in index


def test_missing_folder_is_an_empty_catalog(tmp_path):
    catalog = load_catalog(tmp_path / "no-existe")

    assert not catalog.tables and not catalog.examples


def test_table_without_description_still_lists_its_permitted_columns():
    text = describe_tables(OPERADOR, parse_catalog({}), ["unidad"])

    assert "Tabla unidad" in text and "- id" in text and "- placa" in text


# --- Requirement: El catálogo no concede acceso / El modelo solo recibe lo permitido ------


def test_scenario_described_table_that_is_not_permitted(catalog):
    filtered = filter_catalog(catalog, OPERADOR)

    assert "sueldo" not in filtered.tables
    assert "sueldo" not in table_index(OPERADOR, filtered)
    # Aunque se pida por nombre, una tabla fuera del permiso no se describe.
    assert describe_tables(OPERADOR, filtered, ["sueldo"]) == ""


def test_scenario_column_not_permitted(catalog):
    filtered = filter_catalog(catalog, OPERADOR)

    assert "telefono" not in filtered.tables["conductor"].columns
    assert "telefono" not in describe_tables(OPERADOR, filtered, ["conductor"])
    assert "Celular" not in describe_tables(OPERADOR, filtered, ["conductor"])


def test_scenario_relation_to_a_table_that_is_not_permitted(catalog):
    filtered = filter_catalog(catalog, OPERADOR)
    text = describe_tables(OPERADOR, filtered, ["conductor", "unidad"])

    assert [r.to_table for r in filtered.tables["conductor"].relations] == ["unidad"]
    assert "conductor.unidad_id → unidad.id" in text and "sueldo" not in text


def test_scenario_example_that_uses_something_not_permitted(catalog):
    questions = [example.question for example in filter_catalog(catalog, OPERADOR).examples]

    assert "¿Cuál es el teléfono de cada conductor?" not in questions
    assert len(questions) == 2


def test_relation_is_only_described_when_both_tables_were_chosen(catalog):
    text = describe_tables(OPERADOR, filter_catalog(catalog, OPERADOR), ["conductor"])

    assert "Relación" not in text


# --- Requirement: Catálogo coherente con la fuente -----------------------------------------


def test_valid_catalog_has_no_problems(catalog):
    assert check_catalog(catalog, REGISTERED, SourceDialect.POSTGRES) == []


def test_scenario_column_that_no_longer_exists(catalog):
    registered = {**REGISTERED, "conductor": ["id", "nombre", "estado", "unidad_id"]}

    problems = check_catalog(catalog, registered, SourceDialect.POSTGRES)

    assert any("conductor.telefono" in problem for problem in problems)


def test_table_that_is_not_registered(catalog):
    registered = {name: columns for name, columns in REGISTERED.items() if name != "sueldo"}

    problems = check_catalog(catalog, registered, SourceDialect.POSTGRES)

    assert any("'sueldo' no está registrada" in problem for problem in problems)


def test_scenario_example_with_invalid_sql():
    broken = parse_catalog(
        {
            "tables": {"conductor": {}},
            "examples": [{"question": "Borrar todo", "sql": "DELETE FROM conductor"}],
        }
    )

    problems = check_catalog(broken, REGISTERED, SourceDialect.POSTGRES)

    assert len(problems) == 1 and "Borrar todo" in problems[0]


def test_unreadable_file_names_the_file(tmp_path):
    (tmp_path / "roto.yaml").write_text("tables: [esto no es un mapa", encoding="utf-8")

    with pytest.raises(CatalogError) as raised:
        load_catalog(tmp_path)

    assert "roto.yaml" in str(raised.value)


def test_same_table_in_two_domains_is_an_error(tmp_path):
    for name in ("a.yaml", "b.yaml"):
        (tmp_path / name).write_text("tables:\n  conductor: {}\n", encoding="utf-8")

    with pytest.raises(CatalogError) as raised:
        load_catalog(tmp_path)

    assert "ya está en otro dominio" in str(raised.value)


# --- Requirement: Solo lo relevante para cada pregunta -------------------------------------


def test_scenario_only_the_chosen_tables_are_described(catalog):
    text = describe_tables(OPERADOR, filter_catalog(catalog, OPERADOR), ["unidad"])

    assert "Tabla unidad" in text and "conductor" not in text


def test_most_similar_examples_come_first(catalog):
    found = similar_examples(catalog, "¿cuántos conductores activos tenemos?", limit=1)

    assert [example.question for example in found] == ["¿Cuántos conductores activos hay?"]


def test_draft_tables_are_marked_as_not_reviewed(catalog):
    assert catalog.tables["conductor"].reviewed is True
    assert catalog.tables["unidad"].reviewed is False
