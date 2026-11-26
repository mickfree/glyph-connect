"""Pruebas del panel de configuración (spec `config-panel`)."""

import json

import pytest
from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import call_command

from apps.audit.models import QuestionLog, TokenExchangeFailure
from apps.clients.models import Client
from apps.permissions.effective import effective_permission
from apps.permissions.models import Role, TablePermission
from apps.sources.models import DataSource, SourceColumn, SourceTable
from core import secrets
from tests.core.test_execution import (  # noqa: F401  (fixtures de la base de pruebas)
    PASSWORD,
    PASSWORD_VAR,
    mysql_source,
    source_password,
)

pytestmark = pytest.mark.django_db

HTMX = {"HX-Request": "true"}


def toast_text(response) -> str:
    """Texto de los avisos flotantes que trae una respuesta de htmx (apps/panel/toasts.py)."""
    toasts = json.loads(response["HX-Trigger"])["toast"]
    return " ".join(toast["text"] for toast in toasts)


@pytest.fixture
def extranet(db):
    return DataSource.objects.create(
        name="extranet",
        engine=DataSource.Engine.MYSQL_57,
        host="10.0.0.9",
        port=3306,
        database="extranet_db",
        username="glyph_ro",
        password_env_var="EXTRANET_DB_PASSWORD",
    )


@pytest.fixture
def conductor(extranet):
    table = SourceTable.objects.create(source=extranet, name="conductor")
    for name in ("id", "nombre", "telefono"):
        SourceColumn.objects.create(table=table, name=name)
    return table


@pytest.fixture
def centro(extranet):
    client = Client.objects.create(name="Centro de Control", slug="centro-control")
    client.sources.add(extranet)
    return client


@pytest.fixture
def operador(centro):
    return Role.objects.create(client=centro, name="Operador")


def column_ids(table, *names) -> list[int]:
    return list(table.columns.filter(name__in=names).values_list("pk", flat=True))


def is_fragment(response) -> bool:
    return "<html" not in response.content.decode()


# --- Requirement: Acceso al panel ----------------------------------------------------------

PAGES = [
    "/panel/",
    "/panel/sources/",
    "/panel/sources/new/",
    "/panel/clients/",
    "/panel/clients/new/",
    "/panel/audit/",
    "/panel/audit/exchanges/",
]


@pytest.mark.parametrize("path", PAGES)
def test_scenario_page_renders_for_staff(admin_client, path):
    response = admin_client.get(path)

    assert response.status_code == 200
    assert "Glyph" in response.content.decode()


@pytest.mark.parametrize("path", PAGES)
def test_scenario_anonymous_is_sent_to_login(client, path):
    response = client.get(path)

    assert response.status_code == 302
    assert response["Location"].startswith("/accounts/login/")


def test_anonymous_htmx_request_reloads_into_the_login(client):
    response = client.get("/panel/sources/", headers=HTMX)

    assert response["HX-Redirect"].startswith("/accounts/login/")


def test_scenario_account_that_is_not_staff(client):
    user = get_user_model().objects.create_user("visita", password="x")
    client.force_login(user)

    assert client.get("/panel/").status_code == 403


def test_scenario_staff_without_the_model_permission(client, extranet):
    user = get_user_model().objects.create_user("lector", password="x", is_staff=True)
    user.user_permissions.add(Permission.objects.get(codename="view_datasource"))
    client.force_login(user)

    assert client.get("/panel/sources/").status_code == 200
    assert client.get("/panel/clients/").status_code == 403
    # Puede ver, pero no guardar.
    response = client.post(f"/panel/sources/{extranet.pk}/edit/", {"name": "otra"})
    assert response.status_code == 403
    assert "Editar" not in client.get(f"/panel/sources/{extranet.pk}/").content.decode()


def test_login_lands_on_the_panel(client):
    get_user_model().objects.create_user("ana", password="una-clave-Larga-2026", is_staff=True)

    response = client.post("/accounts/login/", {"login": "ana", "password": "una-clave-Larga-2026"})

    assert response["Location"] == "/panel/"


# --- Requirement: Listados con búsqueda y paginación ---------------------------------------


def test_scenario_htmx_request_gets_only_the_fragment(admin_client, extranet):
    full = admin_client.get("/panel/sources/")
    fragment = admin_client.get("/panel/sources/", headers=HTMX)

    assert not is_fragment(full) and "extranet" in full.content.decode()
    assert is_fragment(fragment) and "extranet" in fragment.content.decode()


def test_scenario_search(admin_client, extranet):
    DataSource.objects.create(
        name="alison", engine="postgres", host="h", port=5432, database="d",
        username="u", password_env_var="ALISON_DB_PASSWORD",
    )  # fmt: skip

    html = admin_client.get("/panel/sources/?q=extra", headers=HTMX).content.decode()

    assert "extranet" in html and "alison" not in html


def test_scenario_pagination(admin_client, extranet):
    SourceTable.objects.bulk_create(
        SourceTable(source=extranet, name=f"tabla_{n:03}") for n in range(65)
    )
    url = f"/panel/sources/{extranet.pk}/"

    first = admin_client.get(url, headers=HTMX).content.decode()
    third = admin_client.get(f"{url}?page=3", headers=HTMX).content.decode()
    searched = admin_client.get(f"{url}?q=tabla_06&page=1", headers=HTMX).content.decode()

    assert "tabla_000" in first and "tabla_030" not in first
    assert "1–30 de 65" in first and "Página 1 de 3" in first
    assert "tabla_064" in third and "Siguiente" not in third
    # El paginador conserva la búsqueda.
    assert "5 de 5" in searched


def test_page_out_of_range_shows_the_last_one(admin_client, extranet, conductor):
    response = admin_client.get(f"/panel/sources/{extranet.pk}/?page=999", headers=HTMX)

    assert response.status_code == 200 and "conductor" in response.content.decode()


# --- Requirement: Fuentes ------------------------------------------------------------------

SOURCE_DATA = {
    "name": "centro_control",
    "engine": "postgres",
    "host": "10.0.0.5",
    "port": 5432,
    "database": "cc",
    "username": "glyph_ro",
    "password": "clave-Sup3rSecreta",
    "timeout_seconds": 10,
    "max_rows": 200,
    "max_connections": 5,
    "is_active": "on",
}


def test_scenario_create_source(admin_client):
    response = admin_client.post("/panel/sources/new/", SOURCE_DATA, headers=HTMX)

    source = DataSource.objects.get(name="centro_control")
    assert response["HX-Redirect"] == f"/panel/sources/{source.pk}/"
    assert LogEntry.objects.filter(object_id=str(source.pk)).exists()


def test_saved_message_waits_for_the_next_page_as_a_toast(admin_client):
    response = admin_client.post("/panel/sources/new/", SOURCE_DATA, headers=HTMX)

    # La redirección no se come el aviso: lo pinta la página a la que lleva.
    assert not response.has_header("HX-Trigger")
    page = admin_client.get(response["HX-Redirect"]).content.decode()
    assert 'class="toast ok"' in page and "Fuente «centro_control» guardada." in page


def test_create_source_without_htmx_redirects(admin_client):
    response = admin_client.post("/panel/sources/new/", SOURCE_DATA)

    assert response.status_code == 302


def test_scenario_invalid_form_returns_the_fragment_with_errors(admin_client):
    data = {**SOURCE_DATA, "name": "con espacios"}

    response = admin_client.post("/panel/sources/new/", data, headers=HTMX)

    assert response.status_code == 200 and is_fragment(response)
    assert "has-error" in response.content.decode()
    assert SOURCE_DATA["password"] not in response.content.decode()
    assert not DataSource.objects.exists()


# Clave de la fuente escrita en el panel (cambio `source-credentials`).

SECRET = "clave-Sup3rSecreta"
WITH_PASSWORD = {**SOURCE_DATA, "password": SECRET}


@pytest.fixture(autouse=True)
def secrets_key(settings):
    settings.GLYPH_SECRETS_KEYS = [secrets.generate_key()]
    return settings.GLYPH_SECRETS_KEYS


@pytest.fixture
def stored(extranet, secrets_key):
    """La fuente `extranet` con la clave guardada cifrada en vez de la variable."""
    extranet.set_password(SECRET)
    extranet.save()
    return extranet


def test_scenario_create_source_with_password_typed_in_the_panel(admin_client, secrets_key):
    response = admin_client.post("/panel/sources/new/", WITH_PASSWORD, headers=HTMX)

    source = DataSource.objects.get(name="centro_control")
    assert response["HX-Redirect"] == f"/panel/sources/{source.pk}/"
    assert source.password_env_var == ""
    assert source.password_encrypted and SECRET not in source.password_encrypted
    assert source.connection().password == SECRET
    assert SECRET not in response.content.decode()
    assert not LogEntry.objects.filter(change_message__contains=SECRET).exists()


def test_scenario_stored_password_is_never_shown(admin_client, stored):
    detail = admin_client.get(f"/panel/sources/{stored.pk}/").content.decode()
    form = admin_client.get(f"/panel/sources/{stored.pk}/edit/").content.decode()
    admin = admin_client.get(f"/admin/sources/datasource/{stored.pk}/change/").content.decode()

    for html in (detail, form, admin):
        assert SECRET not in html and stored.password_encrypted not in html
    assert "Guardada, cifrada" in detail
    assert "Hay una clave guardada" in form
    # El campo existe, es de tipo clave y va vacío.
    assert 'type="password" name="password"' in form
    assert 'name="password" value' not in form
    # El panel no ofrece la variable de entorno: queda en el admin.
    assert 'name="password_env_var"' not in form and 'name="password_env_var"' in admin


def test_scenario_edit_without_touching_the_password(admin_client, stored):
    before = stored.password_encrypted
    data = {**WITH_PASSWORD, "name": "extranet", "password": "", "host": "10.0.0.77"}

    admin_client.post(f"/panel/sources/{stored.pk}/edit/", data, headers=HTMX)

    stored.refresh_from_db()
    assert stored.host == "10.0.0.77"
    assert stored.password_encrypted == before


def test_edit_replaces_the_password_and_logs_only_the_field_name(admin_client, stored):
    data = {**WITH_PASSWORD, "name": "extranet", "password": "otra-Clave-2026"}

    admin_client.post(f"/panel/sources/{stored.pk}/edit/", data, headers=HTMX)

    stored.refresh_from_db()
    assert stored.connection().password == "otra-Clave-2026"
    messages = "".join(LogEntry.objects.values_list("change_message", flat=True))
    assert "password" in messages and "otra-Clave-2026" not in messages


def test_scenario_new_source_without_password(admin_client):
    data = {**WITH_PASSWORD, "password": ""}

    response = admin_client.post("/panel/sources/new/", data, headers=HTMX)

    assert "Escribe la clave de la fuente" in response.content.decode()
    assert not DataSource.objects.exists()


def test_scenario_source_with_environment_variable_keeps_it(admin_client, extranet):
    data = {**WITH_PASSWORD, "name": "extranet", "password": "", "host": "10.0.0.77"}

    html = admin_client.get(f"/panel/sources/{extranet.pk}/edit/").content.decode()
    admin_client.post(f"/panel/sources/{extranet.pk}/edit/", data, headers=HTMX)

    extranet.refresh_from_db()
    assert "EXTRANET_DB_PASSWORD" in html  # el formulario dice de dónde sale hoy la clave
    assert extranet.host == "10.0.0.77"
    assert extranet.password_env_var == "EXTRANET_DB_PASSWORD" and not extranet.password_encrypted


def test_scenario_typing_a_password_replaces_the_environment_variable(admin_client, extranet):
    data = {**WITH_PASSWORD, "name": "extranet"}

    admin_client.post(f"/panel/sources/{extranet.pk}/edit/", data, headers=HTMX)

    extranet.refresh_from_db()
    assert extranet.password_env_var == "" and extranet.connection().password == SECRET


# Borrar una fuente.


def test_scenario_delete_source(admin_client, extranet, conductor, operador):
    permission = TablePermission.objects.create(role=operador, table=conductor)
    pk = extranet.pk

    response = admin_client.post(f"/panel/sources/{pk}/delete/", headers=HTMX)

    assert response["HX-Redirect"] == "/panel/sources/"
    assert not DataSource.objects.exists() and not SourceTable.objects.exists()
    assert not TablePermission.objects.filter(pk=permission.pk).exists()
    # El cliente y el rol siguen; solo pierden la fuente.
    assert Role.objects.filter(pk=operador.pk).exists() and not operador.client.sources.exists()
    assert LogEntry.objects.filter(object_id=str(pk), action_flag=3).exists()


def test_scenario_delete_needs_an_explicit_action(admin_client, extranet):
    response = admin_client.get(f"/panel/sources/{extranet.pk}/delete/")

    assert response.status_code == 405 and DataSource.objects.exists()


def test_scenario_delete_needs_the_permission(client, extranet):
    user = get_user_model().objects.create_user("lector", password="x", is_staff=True)
    user.user_permissions.add(Permission.objects.get(codename="view_datasource"))
    client.force_login(user)

    response = client.post(f"/panel/sources/{extranet.pk}/delete/")

    assert response.status_code == 403 and DataSource.objects.exists()
    assert "Borrar" not in client.get(f"/panel/sources/{extranet.pk}/").content.decode()


def test_delete_button_warns_about_what_is_lost(admin_client, extranet, conductor, centro):
    html = admin_client.get(f"/panel/sources/{extranet.pk}/").content.decode()

    assert "sus 1 tablas registradas" in html and "Centro de Control" in html


def test_scenario_no_encryption_key(admin_client, settings):
    settings.GLYPH_SECRETS_KEYS = []

    response = admin_client.post("/panel/sources/new/", WITH_PASSWORD, headers=HTMX)

    assert "GLYPH_SECRETS_KEY" in response.content.decode()
    assert SECRET not in response.content.decode()
    assert not DataSource.objects.exists()


def test_scenario_test_connection_with_stored_password(
    admin_client,
    mysql_source,  # noqa: F811
    secrets_key,
    monkeypatch,
):
    monkeypatch.delenv(PASSWORD_VAR)
    source = DataSource(
        name="extranet", engine="mysql57", host=mysql_source.host, port=mysql_source.port,
        database=mysql_source.database, username=mysql_source.username,
    )  # fmt: skip
    source.set_password(PASSWORD)
    source.save()

    ok = admin_client.post(f"/panel/sources/{source.pk}/test/", headers=HTMX)

    assert "Conexión correcta" in toast_text(ok)


def test_scenario_stored_password_with_another_key(admin_client, stored, settings):
    settings.GLYPH_SECRETS_KEYS = [secrets.generate_key()]

    text = toast_text(admin_client.post(f"/panel/sources/{stored.pk}/test/", headers=HTMX))

    assert "No se pudo conectar" in text and "GLYPH_SECRETS_KEY" in text
    assert stored.password_encrypted not in text


def test_reencrypt_command_moves_passwords_to_the_new_key(stored, settings):
    old_key = settings.GLYPH_SECRETS_KEYS[0]
    new_key = secrets.generate_key()
    settings.GLYPH_SECRETS_KEYS = [new_key, old_key]

    call_command("reencrypt_source_passwords")

    settings.GLYPH_SECRETS_KEYS = [new_key]
    stored.refresh_from_db()
    assert stored.connection().password == SECRET


def test_scenario_test_connection(admin_client, mysql_source):  # noqa: F811
    source = DataSource.objects.create(
        name="extranet", engine="mysql57", host=mysql_source.host, port=mysql_source.port,
        database=mysql_source.database, username=mysql_source.username,
        password_env_var=PASSWORD_VAR,
    )  # fmt: skip

    ok = admin_client.post(f"/panel/sources/{source.pk}/test/", headers=HTMX)
    source.port = 1
    source.save()
    down = admin_client.post(f"/panel/sources/{source.pk}/test/", headers=HTMX)

    assert "Conexión correcta" in toast_text(ok)
    assert "No se pudo conectar" in toast_text(down)
    assert "glyph" not in toast_text(down).replace("Glyph", "")  # sin la clave


def test_scenario_sync_tables_from_the_panel(admin_client, mysql_source):  # noqa: F811
    source = DataSource.objects.create(
        name="extranet", engine="mysql57", host=mysql_source.host, port=mysql_source.port,
        database=mysql_source.database, username=mysql_source.username,
        password_env_var=PASSWORD_VAR,
    )  # fmt: skip

    response = admin_client.post(
        f"/panel/sources/{source.pk}/sync/", {"prefix": "cond"}, headers=HTMX
    )

    triggers = json.loads(response["HX-Trigger"])
    assert "tables-changed" in triggers
    assert "Nuevas: 1 tablas y 3 columnas" in toast_text(response)
    assert [t.name for t in source.tables.all()] == ["conductor"]
    # Registrar no concede nada.
    assert not TablePermission.objects.exists()


def test_sync_without_the_password_variable_names_it(admin_client, extranet):
    response = admin_client.post(f"/panel/sources/{extranet.pk}/sync/", headers=HTMX)

    assert "EXTRANET_DB_PASSWORD" in toast_text(response) and not extranet.tables.exists()


def test_table_columns_fragment(admin_client, conductor):
    html = admin_client.get(f"/panel/tables/{conductor.pk}/columns/", headers=HTMX).content.decode()

    assert "telefono" in html


@pytest.mark.parametrize("action", ["test", "sync"])
def test_source_actions_require_post(admin_client, extranet, action):
    assert admin_client.get(f"/panel/sources/{extranet.pk}/{action}/").status_code == 405


# --- Requirement: Clientes, credencial y roles ---------------------------------------------


def test_scenario_create_client_with_sources_and_origins(admin_client, extranet):
    data = {
        "name": "Portal",
        "slug": "portal",
        "is_active": "on",
        "allowed_origins": "https://portal.ejemplo.pe/\n\nhttps://portal.ejemplo.pe",
        "sources": [extranet.pk],
    }

    admin_client.post("/panel/clients/new/", data, headers=HTMX)

    client = Client.objects.get(slug="portal")
    assert client.origin_list == ["https://portal.ejemplo.pe"]
    assert list(client.sources.all()) == [extranet]


@pytest.mark.parametrize(
    "origin", ["portal.ejemplo.pe", "https://*.ejemplo.pe", "https://a.pe/ruta", "ftp://a.pe"]
)
def test_scenario_invalid_origin_is_rejected(admin_client, origin):
    data = {"name": "Portal", "slug": "portal", "allowed_origins": origin}

    response = admin_client.post("/panel/clients/new/", data, headers=HTMX)

    assert response.status_code == 200 and not Client.objects.exists()


def test_scenario_credential_is_shown_once(admin_client, centro):
    response = admin_client.post(f"/panel/clients/{centro.pk}/credential/", headers=HTMX)
    html = response.content.decode()
    credential = html.split('id="credential-value">')[1].split("<")[0]

    assert Client.from_credential(credential) == centro
    assert response["Cache-Control"] == "no-store"
    # No vuelve a aparecer, ni en la página ni en el registro de cambios.
    assert credential not in admin_client.get(f"/panel/clients/{centro.pk}/").content.decode()
    assert not LogEntry.objects.filter(change_message__contains=credential).exists()
    assert LogEntry.objects.filter(change_message__contains="Credencial generada").exists()


def test_generating_a_credential_invalidates_the_previous_one(admin_client, centro):
    old = centro.rotate_credential()

    admin_client.post(f"/panel/clients/{centro.pk}/credential/", headers=HTMX)

    assert Client.from_credential(old) is None


def test_credential_requires_post(admin_client, centro):
    assert admin_client.get(f"/panel/clients/{centro.pk}/credential/").status_code == 405
    assert Client.objects.get(pk=centro.pk).credential_hash is None


def test_scenario_add_and_delete_role(admin_client, centro):
    url = f"/panel/clients/{centro.pk}/roles/"

    added = admin_client.post(url, {"name": " Operador "}, headers=HTMX)
    repeated = admin_client.post(url, {"name": "Operador"}, headers=HTMX)

    role = centro.roles.get()
    assert role.name == "Operador" and is_fragment(added)
    assert "ya está registrado" in repeated.content.decode()

    removed = admin_client.post(f"/panel/roles/{role.pk}/delete/", headers=HTMX)
    assert not centro.roles.exists() and "no tiene roles" in removed.content.decode()


# --- Requirement: Matriz de permisos por rol -----------------------------------------------


def test_scenario_matrix_lists_tables_as_denied_by_default(admin_client, operador, conductor):
    html = admin_client.get(f"/panel/roles/{operador.pk}/").content.decode()

    assert "conductor" in html and "Sin acceso" in html
    assert effective_permission("centro-control", "Operador") == {}


def test_scenario_grant_some_columns(admin_client, operador, conductor):
    url = f"/panel/roles/{operador.pk}/tables/{conductor.pk}/"

    editor = admin_client.get(f"{url}?edit=1", headers=HTMX).content.decode()
    saved = admin_client.post(
        url, {"mode": "some", "columns": column_ids(conductor, "id", "nombre")}, headers=HTMX
    )

    assert "telefono" in editor and 'name="mode"' in editor
    assert "2 de 3 columnas" in saved.content.decode() and is_fragment(saved)
    access = effective_permission("centro-control", "Operador")["extranet"]
    assert access.allowed.tables == {"conductor": frozenset({"id", "nombre"})}
    assert LogEntry.objects.filter(change_message__contains="conductor").exists()


def test_scenario_grant_all_columns_includes_future_ones(admin_client, operador, conductor):
    url = f"/panel/roles/{operador.pk}/tables/{conductor.pk}/"

    saved = admin_client.post(url, {"mode": "all"}, headers=HTMX)
    SourceColumn.objects.create(table=conductor, name="licencia")

    assert "Todas las columnas" in saved.content.decode()
    access = effective_permission("centro-control", "Operador")["extranet"]
    assert "licencia" in access.allowed.tables["conductor"]


@pytest.mark.parametrize("data", [{"mode": "none"}, {"mode": "some"}, {}])
def test_scenario_revoke_access(admin_client, operador, conductor, data):
    url = f"/panel/roles/{operador.pk}/tables/{conductor.pk}/"
    admin_client.post(url, {"mode": "all"}, headers=HTMX)

    saved = admin_client.post(url, data, headers=HTMX)

    assert "Sin acceso" in saved.content.decode()
    assert effective_permission("centro-control", "Operador") == {}


def test_scenario_columns_of_another_table_are_ignored(admin_client, operador, conductor, extranet):
    other = SourceTable.objects.create(source=extranet, name="empleado")
    salary = SourceColumn.objects.create(table=other, name="sueldo")
    url = f"/panel/roles/{operador.pk}/tables/{conductor.pk}/"

    admin_client.post(
        url, {"mode": "some", "columns": [salary.pk, *column_ids(conductor, "id")]}, headers=HTMX
    )

    access = effective_permission("centro-control", "Operador")["extranet"]
    assert access.allowed.tables == {"conductor": frozenset({"id"})}


def test_scenario_table_of_a_source_not_assigned_to_the_client(admin_client, operador):
    alison = DataSource.objects.create(
        name="alison", engine="postgres", host="h", port=5432, database="d",
        username="u", password_env_var="ALISON_DB_PASSWORD",
    )  # fmt: skip
    payroll = SourceTable.objects.create(source=alison, name="planilla")
    url = f"/panel/roles/{operador.pk}/tables/{payroll.pk}/"

    response = admin_client.post(url, {"mode": "all"}, headers=HTMX)

    assert response.status_code == 404
    assert not TablePermission.objects.exists()
    assert "alison" not in admin_client.get(f"/panel/roles/{operador.pk}/").content.decode()


def test_matrix_filter_only_granted(admin_client, operador, conductor, extranet):
    SourceTable.objects.create(source=extranet, name="vehiculo")
    admin_client.post(
        f"/panel/roles/{operador.pk}/tables/{conductor.pk}/", {"mode": "all"}, headers=HTMX
    )

    html = admin_client.get(
        f"/panel/roles/{operador.pk}/?only_granted=on", headers=HTMX
    ).content.decode()

    assert "conductor" in html and "vehiculo" not in html


def test_viewer_cannot_change_permissions(client, operador, conductor):
    user = get_user_model().objects.create_user("lector", password="x", is_staff=True)
    user.user_permissions.add(Permission.objects.get(codename="view_tablepermission"))
    client.force_login(user)
    url = f"/panel/roles/{operador.pk}/tables/{conductor.pk}/"

    assert client.get(f"/panel/roles/{operador.pk}/").status_code == 200
    assert client.post(url, {"mode": "all"}, headers=HTMX).status_code == 403
    assert not TablePermission.objects.exists()


# --- Requirement: Auditoría de solo consulta -----------------------------------------------


@pytest.fixture
def questions(db):
    def create(user, outcome, text):
        return QuestionLog.objects.create(
            client="centro-control", user=user, role="Operador", question=text,
            source="extranet", outcome=outcome,
        )  # fmt: skip

    return [
        create("42", "rejected", "rechazada del 42"),
        create("42", "answered", "respondida del 42"),
        create("77", "rejected", "rechazada del 77"),
    ]


def test_scenario_filter_rejections_of_one_user(admin_client, questions):
    html = admin_client.get("/panel/audit/?user=42&outcome=rejected", headers=HTMX).content.decode()

    assert "rechazada del 42" in html
    assert "respondida del 42" not in html and "rechazada del 77" not in html


def test_audit_date_filter(admin_client, questions):
    future = admin_client.get("/panel/audit/?date_from=2999-01-01", headers=HTMX).content.decode()
    past = admin_client.get("/panel/audit/?date_to=2999-01-01&date_from=texto", headers=HTMX)

    assert "No hay preguntas" in future
    assert "rechazada del 42" in past.content.decode()


def test_scenario_question_detail_shows_its_queries(admin_client, questions):
    question = questions[0]
    question.queries.create(
        position=1, status="rejected", generated_sql="SELECT telefono FROM conductor",
        rule="column_not_allowed", reason="La columna telefono no está permitida.",
    )  # fmt: skip

    html = admin_client.get(f"/panel/audit/{question.pk}/").content.decode()

    assert "SELECT telefono FROM conductor" in html and "column_not_allowed" in html


def test_scenario_audit_offers_no_way_to_change_records(admin_client, questions):
    question = questions[0]

    for method in (admin_client.post, admin_client.delete, admin_client.put):
        method(f"/panel/audit/{question.pk}/")
        method("/panel/audit/")

    assert QuestionLog.objects.count() == 3
    assert QuestionLog.objects.get(pk=question.pk).question == "rechazada del 42"


def test_failed_exchanges_list_and_filter(admin_client):
    TokenExchangeFailure.objects.create(reason="invalid_credential", remote_addr="203.0.113.9")
    TokenExchangeFailure.objects.create(reason="role_not_registered", remote_addr="198.51.100.7")

    html = admin_client.get(
        "/panel/audit/exchanges/?reason=invalid_credential", headers=HTMX
    ).content.decode()

    assert "203.0.113.9" in html and "198.51.100.7" not in html


# --- Inicio --------------------------------------------------------------------------------


def test_dashboard_points_out_what_is_incomplete(admin_client, operador):
    html = admin_client.get("/panel/").content.decode()

    assert "no tiene credencial" in html
    assert "no tiene tablas registradas" in html
    assert "no tiene permisos" in html


# --- Plantillas ----------------------------------------------------------------------------


def test_no_template_comment_leaks_into_the_pages(admin_client, operador, conductor, questions):
    pages = [
        *PAGES,
        f"/panel/sources/{conductor.source_id}/",
        f"/panel/clients/{operador.client_id}/",
        f"/panel/roles/{operador.pk}/",
        f"/panel/roles/{operador.pk}/tables/{conductor.pk}/?edit=1",
        f"/panel/audit/{questions[0].pk}/",
    ]

    for path in pages:
        html = admin_client.get(path).content.decode()
        assert "{#" not in html and "#}" not in html, path
        assert "<c-" not in html and "{%" not in html, path
