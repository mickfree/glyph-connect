"""Pruebas de la spec `permissions`. Cada prueba nombra el escenario que cubre."""

import pytest

from apps.clients.models import Client
from apps.permissions.effective import effective_permission
from apps.permissions.models import Role, TablePermission
from apps.sources.models import DataSource, SourceColumn, SourceTable
from core.sql_validation import SourceDialect, validate_sql

pytestmark = pytest.mark.django_db


def make_source(name: str, engine: str = "postgres", **extra) -> DataSource:
    return DataSource.objects.create(
        name=name,
        engine=engine,
        host="localhost",
        port=5432,
        database=name,
        username="chat_lectura",
        password_env_var=f"{name.upper()}_DB_PASSWORD",
        **extra,
    )


def make_table(source: DataSource, name: str, columns: list[str]) -> SourceTable:
    table = SourceTable.objects.create(source=source, name=name)
    SourceColumn.objects.bulk_create(SourceColumn(table=table, name=c) for c in columns)
    return table


def grant(role: Role, table: SourceTable, columns: list[str] | None = None, *, all_columns=False):
    permission = TablePermission.objects.create(role=role, table=table, all_columns=all_columns)
    if columns:
        permission.columns.set(table.columns.filter(name__in=columns))
    return permission


@pytest.fixture
def world():
    """Centro de Control con centro_control y extranet asignadas; alison existe pero no es suya."""
    centro = make_source("centro_control")
    extranet = make_source("extranet", engine="mysql57", max_rows=150, timeout_seconds=15)
    alison = make_source("alison")

    tables = {
        "conductor": make_table(centro, "conductor", ["id", "nombre", "estado", "telefono"]),
        "riesgo": make_table(centro, "riesgo_viaje_dia", ["conductor", "dia", "puntaje"]),
        "manifiesto": make_table(extranet, "ochg_op_manifiesto", ["idmanifiesto", "estado"]),
        "inventario": make_table(alison, "inventario", ["codigo", "stock"]),
    }

    client = Client.objects.create(name="Centro de Control", slug="centro-control")
    client.sources.set([centro, extranet])
    operator = Role.objects.create(client=client, name="Operador")
    administrator = Role.objects.create(client=client, name="Administrador")

    return {
        "client": client,
        "operator": operator,
        "administrator": administrator,
        "sources": {"centro": centro, "extranet": extranet, "alison": alison},
        "tables": tables,
    }


# --- Requirement: Denegado por defecto -----------------------------------------------------


def test_scenario_new_source_is_visible_to_nobody(world):
    grant(world["operator"], world["tables"]["conductor"], ["nombre"])
    make_table(make_source("nueva"), "datos", ["a"])

    assert "nueva" not in effective_permission("centro-control", "Operador")


def test_scenario_role_without_permissions_is_empty(world):
    assert effective_permission("centro-control", "Operador") == {}


def test_unknown_role_is_empty(world):
    grant(world["operator"], world["tables"]["conductor"], ["nombre"])

    assert effective_permission("centro-control", "Supervisor") == {}


def test_unknown_or_inactive_client_is_empty(world):
    grant(world["operator"], world["tables"]["conductor"], ["nombre"])
    assert effective_permission("no-existe", "Operador") == {}

    world["client"].is_active = False
    world["client"].save()
    assert effective_permission("centro-control", "Operador") == {}


def test_table_without_columns_is_not_visible(world):
    grant(world["operator"], world["tables"]["conductor"], columns=None)

    assert effective_permission("centro-control", "Operador") == {}


# --- Requirement: Fuentes permitidas por cliente -------------------------------------------


def test_scenario_source_not_assigned_to_client(world):
    # El rol tiene marcada una tabla de alison, pero el cliente no tiene esa fuente.
    grant(world["operator"], world["tables"]["inventario"], all_columns=True)
    grant(world["operator"], world["tables"]["conductor"], ["nombre"])

    permission = effective_permission("centro-control", "Operador")

    assert set(permission) == {"centro_control"}


def test_scenario_source_removed_from_client(world):
    grant(world["operator"], world["tables"]["manifiesto"], all_columns=True)
    assert "extranet" in effective_permission("centro-control", "Operador")

    world["client"].sources.remove(world["sources"]["extranet"])

    assert effective_permission("centro-control", "Operador") == {}
    # El permiso sigue marcado en el rol; simplemente deja de tener efecto.
    assert TablePermission.objects.filter(role=world["operator"]).count() == 1


def test_inactive_source_is_excluded(world):
    grant(world["operator"], world["tables"]["manifiesto"], all_columns=True)
    extranet = world["sources"]["extranet"]
    extranet.is_active = False
    extranet.save()

    assert effective_permission("centro-control", "Operador") == {}


# --- Requirement: Tablas y columnas permitidas por rol -------------------------------------


def test_scenario_restricted_columns(world):
    grant(world["operator"], world["tables"]["conductor"], ["nombre", "estado"])

    allowed = effective_permission("centro-control", "Operador")["centro_control"].allowed

    assert allowed.tables == {"conductor": frozenset({"nombre", "estado"})}


def test_scenario_two_roles_same_table(world):
    grant(world["operator"], world["tables"]["conductor"], ["nombre", "estado"])
    grant(world["administrator"], world["tables"]["conductor"], all_columns=True)

    operator = effective_permission("centro-control", "Operador")["centro_control"].allowed
    administrator = effective_permission("centro-control", "Administrador")[
        "centro_control"
    ].allowed

    assert operator.tables["conductor"] == frozenset({"nombre", "estado"})
    assert administrator.tables["conductor"] == frozenset({"id", "nombre", "estado", "telefono"})


def test_scenario_new_column_on_explicit_list_is_not_allowed(world):
    conductor = world["tables"]["conductor"]
    grant(world["operator"], conductor, ["nombre", "estado"])
    grant(world["administrator"], conductor, all_columns=True)

    SourceColumn.objects.create(table=conductor, name="dni")

    operator = effective_permission("centro-control", "Operador")["centro_control"].allowed
    administrator = effective_permission("centro-control", "Administrador")[
        "centro_control"
    ].allowed
    assert "dni" not in operator.tables["conductor"]
    # «Todas» se eligió de forma explícita, así que sí incluye la columna nueva.
    assert "dni" in administrator.tables["conductor"]


# --- Requirement: Los roles pertenecen a un cliente ----------------------------------------


def test_scenario_same_role_name_in_another_client(world):
    grant(world["administrator"], world["tables"]["conductor"], all_columns=True)

    other = Client.objects.create(name="Portal", slug="portal")
    other.sources.set([world["sources"]["extranet"]])
    other_admin = Role.objects.create(client=other, name="Administrador")
    grant(other_admin, world["tables"]["manifiesto"], ["estado"])

    permission = effective_permission("portal", "Administrador")

    assert set(permission) == {"extranet"}
    assert permission["extranet"].allowed.tables == {"ochg_op_manifiesto": frozenset({"estado"})}


# --- Requirement: Permiso efectivo ---------------------------------------------------------


def test_scenario_model_only_sees_effective_permission(world):
    grant(world["operator"], world["tables"]["conductor"], ["nombre"])
    grant(world["administrator"], world["tables"]["riesgo"], all_columns=True)

    allowed = effective_permission("centro-control", "Operador")["centro_control"].allowed

    assert "riesgo_viaje_dia" not in allowed.tables


def test_source_limits_and_dialect_travel_with_the_permission(world):
    grant(world["operator"], world["tables"]["manifiesto"], all_columns=True)

    access = effective_permission("centro-control", "Operador")["extranet"]

    assert access.dialect is SourceDialect.MYSQL_57
    assert access.max_rows == 150
    assert access.timeout_seconds == 15


def test_effective_permission_feeds_sql_validation(world):
    grant(world["operator"], world["tables"]["conductor"], ["nombre", "estado"])
    access = effective_permission("centro-control", "Operador")["centro_control"]

    accepted = validate_sql(
        "SELECT * FROM conductor", access.allowed, access.dialect, access.max_rows
    )
    rejected = validate_sql(
        "SELECT telefono FROM conductor", access.allowed, access.dialect, access.max_rows
    )

    assert accepted.accepted and "telefono" not in accepted.sql
    assert rejected.rule == "column_not_allowed"


# --- Requirement: Los cambios aplican de inmediato y quedan registrados --------------------


def test_scenario_removing_a_column_applies_to_next_question(world):
    permission = grant(world["operator"], world["tables"]["conductor"], ["nombre", "telefono"])
    before = effective_permission("centro-control", "Operador")["centro_control"].allowed
    assert "telefono" in before.tables["conductor"]

    permission.columns.remove(world["tables"]["conductor"].columns.get(name="telefono"))

    after = effective_permission("centro-control", "Operador")["centro_control"].allowed
    assert "telefono" not in after.tables["conductor"]


def test_scenario_admin_change_is_recorded(admin_client, admin_user, world):
    from django.contrib.admin.models import LogEntry

    permission = grant(world["operator"], world["tables"]["conductor"], ["nombre", "telefono"])
    nombre = world["tables"]["conductor"].columns.get(name="nombre")

    response = admin_client.post(
        f"/admin/permissions/tablepermission/{permission.pk}/change/",
        {
            "role": world["operator"].pk,
            "table": world["tables"]["conductor"].pk,
            "columns": [nombre.pk],
        },
    )

    assert response.status_code == 302, response.content.decode()[:500]
    assert list(permission.columns.values_list("name", flat=True)) == ["nombre"]
    entry = LogEntry.objects.get(object_id=str(permission.pk))
    assert entry.user == admin_user


def test_admin_rejects_columns_of_another_table(admin_client, world):
    permission = grant(world["operator"], world["tables"]["conductor"], ["nombre"])
    foreign = world["tables"]["riesgo"].columns.get(name="puntaje")

    response = admin_client.post(
        f"/admin/permissions/tablepermission/{permission.pk}/change/",
        {
            "role": world["operator"].pk,
            "table": world["tables"]["conductor"].pk,
            "columns": [foreign.pk],
        },
    )

    assert response.status_code == 200  # el formulario vuelve con error, no guarda
    assert list(permission.columns.values_list("name", flat=True)) == ["nombre"]
