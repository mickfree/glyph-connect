"""La fuente registrada en el admin, usada de punta a punta contra una base real."""

from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from apps.clients.models import Client
from apps.permissions.effective import effective_permission
from apps.permissions.models import Role, TablePermission
from apps.sources.models import DataSource, SourceColumn
from core import secrets
from core.execution import run_query
from tests.core.test_execution import (  # noqa: F401  (fixtures de la base de pruebas)
    PASSWORD,
    mysql_source,
    postgres_source,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def extranet(mysql_source, settings):  # noqa: F811
    settings.GLYPH_SECRETS_KEYS = [secrets.generate_key()]
    source = DataSource(
        name="extranet",
        engine=DataSource.Engine.MYSQL_57,
        host=mysql_source.host,
        port=mysql_source.port,
        database=mysql_source.database,
        username=mysql_source.username,
    )
    source.set_password(PASSWORD)
    source.save()
    return source


def sync(*args) -> str:
    out = StringIO()
    call_command("sync_source_schema", *args, stdout=out)
    return out.getvalue()


def test_sync_registers_tables_and_columns(extranet):
    output = sync("extranet")

    conductor = extranet.tables.get(name="conductor")
    assert [c.name for c in conductor.columns.all()] == ["id", "nombre", "telefono"]
    assert "2 tablas y 4 columnas nuevas" in output


def test_sync_is_repeatable_and_never_deletes(extranet):
    sync("extranet")
    conductor = extranet.tables.get(name="conductor")
    SourceColumn.objects.create(table=conductor, name="columna_borrada")

    output = sync("extranet")

    assert "0 tablas y 0 columnas nuevas" in output
    assert "conductor.columna_borrada" in output
    assert conductor.columns.filter(name="columna_borrada").exists()


def test_sync_with_prefix_and_dry_run(extranet):
    assert "1 tablas y 3 columnas" in sync("extranet", "--prefix", "cond", "--dry-run")
    assert not extranet.tables.exists()

    sync("extranet", "--prefix", "cond")
    assert [t.name for t in extranet.tables.all()] == ["conductor"]


def test_sync_of_unknown_source_fails():
    with pytest.raises(CommandError, match="No existe la fuente"):
        sync("no-existe")


def test_sync_without_stored_password_fails(extranet):
    extranet.clear_password()
    extranet.save()

    with pytest.raises(CommandError, match="no tiene clave"):
        sync("extranet")


def test_registering_tables_grants_nothing(extranet):
    sync("extranet")
    client = Client.objects.create(name="Centro de Control", slug="centro-control")
    client.sources.add(extranet)
    Role.objects.create(client=client, name="Operador")

    assert effective_permission("centro-control", "Operador") == {}


def test_configured_permission_end_to_end(extranet):
    """Fuente sincronizada → permiso por rol → validación → ejecución en MySQL 5.7."""
    sync("extranet")
    client = Client.objects.create(name="Centro de Control", slug="centro-control")
    client.sources.add(extranet)
    role = Role.objects.create(client=client, name="Operador")
    conductor = extranet.tables.get(name="conductor")
    permission = TablePermission.objects.create(role=role, table=conductor)
    permission.columns.set(conductor.columns.filter(name__in=["id", "nombre"]))

    access = effective_permission("centro-control", "Operador")["extranet"]
    connection = extranet.connection()
    allowed = run_query(lambda _: "SELECT * FROM conductor ORDER BY id", access, connection)
    denied = run_query(lambda _: "SELECT telefono FROM conductor", access, connection)

    assert allowed.result.columns == ("id", "nombre")
    assert allowed.result.row_count == 3
    assert denied.result is None
    assert {a.validation.rule for a in denied.attempts} == {"column_not_allowed"}
