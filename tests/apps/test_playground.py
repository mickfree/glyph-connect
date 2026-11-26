"""Pruebas de la zona de pruebas del panel (spec `playground`) y del perfil de modelos."""

import json

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.audit.models import ModelUsage, QueryLog, QuestionLog
from apps.clients.models import Client
from apps.llm import profiles
from apps.llm.models import DEFAULT_MODELS, ModelProfile
from apps.permissions.models import Role, TablePermission
from apps.sources.models import DataSource, SourceColumn, SourceTable
from core import llm
from core.llm.fake import FakeProvider
from tests.core.test_execution import (  # noqa: F401  (fixtures de la base de pruebas)
    PASSWORD_VAR,
    postgres_source,
    source_password,
)

pytestmark = pytest.mark.django_db

HTMX = {"HX-Request": "true"}
URL = "/panel/playground/"


@pytest.fixture
def operador(postgres_source):  # noqa: F811
    """Rol Operador de Centro de Control: ve `conductor` (sin telefono) en la fuente de pruebas."""
    source = DataSource.objects.create(
        name="extranet", engine="postgres", host=postgres_source.host, port=postgres_source.port,
        database=postgres_source.database, username=postgres_source.username,
        password_env_var=PASSWORD_VAR,
    )  # fmt: skip
    table = SourceTable.objects.create(source=source, name="conductor")
    columns = [
        SourceColumn.objects.create(table=table, name=n) for n in ("id", "nombre", "telefono")
    ]
    client = Client.objects.create(name="Centro de Control", slug="centro-control")
    client.sources.add(source)
    role = Role.objects.create(client=client, name="Operador")
    permission = TablePermission.objects.create(role=role, table=table)
    permission.columns.set(columns[:2])
    return role


@pytest.fixture
def fake(monkeypatch):
    """Reemplaza el proveedor de modelos por uno falso que cuenta los conductores."""
    provider = FakeProvider(
        {
            llm.REWRITE: {
                "kind": "data",
                "question": "¿Cuántos conductores hay?",
                "clarification": "",
            },
            llm.SELECT_TABLES: {"status": "ok", "source": "extranet", "tables": ["conductor"]},
            llm.GENERATE_SQL: {"sql": "SELECT count(*) AS total FROM conductor"},
            llm.ANSWER: "Hay 3 conductores.",
        }
    )
    monkeypatch.setattr(profiles, "build_provider", lambda *args: provider)
    return provider


def post(client, role, text, mode="question", **extra):
    data = {"role": role.pk, "mode": mode, "text": text, **extra}
    return client.post(URL, data, headers=HTMX)


# --- Requirement: Acceso ------------------------------------------------------------------


def test_scenario_page_renders_for_staff_with_the_permission(admin_client, operador):
    html = admin_client.get(URL).content.decode()

    assert "Zona de pruebas" in html and "Centro de Control · Operador" in html


def test_page_reads_the_roles_once(admin_client, operador):
    with CaptureQueriesContext(connection) as queries:
        admin_client.get(URL)

    role_queries = [q for q in queries if 'FROM "permissions_role"' in q["sql"]]
    assert len(role_queries) == 1


def test_scenario_staff_without_the_permission(client, operador):
    user = get_user_model().objects.create_user("config", password="x", is_staff=True)
    # Poder configurar fuentes y permisos no da acceso a ver filas con otro rol.
    user.user_permissions.add(*Permission.objects.filter(codename__startswith="view_"))
    client.force_login(user)

    assert client.get(URL).status_code == 403
    assert post(client, operador, "SELECT nombre FROM conductor", "sql").status_code == 403
    assert "Zona de pruebas" not in client.get("/panel/").content.decode()


def test_anonymous_is_sent_to_login(client):
    assert client.get(URL).status_code == 302


# --- Requirement: Probar una consulta SQL -------------------------------------------------


def test_scenario_sql_within_the_permission(admin_client, operador):
    html = post(
        admin_client, operador, "SELECT nombre FROM conductor ORDER BY id", "sql"
    ).content.decode()

    assert "Ana" in html and "Luis" in html and "Ejecutada" in html
    assert "SQL final (el que se ejecuta)" in html


def test_scenario_sql_outside_the_permission(admin_client, operador):
    html = post(
        admin_client, operador, "SELECT nombre, telefono FROM conductor", "sql"
    ).content.decode()

    assert "Rechazada por la validación" in html and "900000001" not in html
    # Al personal sí se le muestra el motivo: para eso es la zona de pruebas.
    assert "telefono" in html


def test_sql_mode_calls_no_model(admin_client, operador, fake):
    post(admin_client, operador, "SELECT nombre FROM conductor", "sql")

    assert fake.requests == []


def test_sql_that_writes_is_rejected(admin_client, operador):
    html = post(admin_client, operador, "DELETE FROM conductor", "sql").content.decode()

    assert "Rechazada por la validación" in html
    assert (
        "Ana"
        in post(admin_client, operador, "SELECT nombre FROM conductor", "sql").content.decode()
    )


# --- Requirement: Probar una pregunta -----------------------------------------------------


def test_scenario_question_shows_every_step(admin_client, operador, fake):
    html = post(admin_client, operador, "cuantos choferes hay").content.decode()

    for step in ("Reescribir la pregunta", "Elegir fuente y tablas", "Generar el SQL",
                 "Validar y ejecutar", "Redactar la respuesta"):  # fmt: skip
        assert step in html
    assert "SELECT count(*) AS total FROM conductor" in html
    assert "¿Cuántos conductores hay?" in html and "cuantos choferes hay" in html
    assert "<td>3</td>" in html
    assert DEFAULT_MODELS["generate_sql"] in html


def test_scenario_missing_api_key_names_the_variable(admin_client, operador, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    html = post(admin_client, operador, "cuantos choferes hay").content.decode()

    assert "ANTHROPIC_API_KEY" in html and "Fallida" in html
    # El usuario final vería solo el mensaje genérico.
    assert "No pude responder en este momento" in html


def test_follow_up_question_carries_the_conversation(admin_client, operador, fake):
    post(admin_client, operador, "cuantos choferes hay")
    html = post(admin_client, operador, "¿y activos?").content.decode()

    sent = fake.last(llm.REWRITE).messages[0].content
    assert "cuantos choferes hay" in sent and "¿y activos?" in sent
    assert "con 2 mensajes de contexto" in html
    # Lo que se recuerda es el texto de la respuesta, nunca las filas.
    assert admin_client.session["playground_conversation"]["messages"][1]["content"]


def test_new_conversation_forgets_the_context(admin_client, operador, fake):
    post(admin_client, operador, "cuantos choferes hay")
    admin_client.post("/panel/playground/reset/", headers=HTMX)
    post(admin_client, operador, "¿y activos?")

    assert "cuantos choferes hay" not in fake.last(llm.REWRITE).messages[0].content


def test_empty_text_shows_the_error(admin_client, operador):
    html = post(admin_client, operador, "").content.decode()

    assert "Este campo es obligatorio" in html and not QuestionLog.objects.exists()


# --- Requirement: Las pruebas quedan en la auditoría --------------------------------------


def test_scenario_question_is_audited_as_playground(admin_client, operador, fake):
    post(admin_client, operador, "cuantos choferes hay")

    log = QuestionLog.objects.get()
    assert log.channel == QuestionLog.Channel.PLAYGROUND
    assert (log.client, log.role, log.user) == ("centro-control", "Operador", "panel:admin")
    assert log.question == "cuantos choferes hay" and log.outcome == "answered"
    assert QueryLog.objects.get().row_count == 1
    assert [u.step for u in ModelUsage.objects.order_by("id")] == [
        llm.REWRITE, llm.SELECT_TABLES, llm.GENERATE_SQL,
    ]  # fmt: skip


def test_rejected_sql_is_audited_without_rows(admin_client, operador):
    post(admin_client, operador, "SELECT telefono FROM conductor", "sql")

    log = QuestionLog.objects.get()
    assert log.outcome == "rejected" and log.channel == "playground"
    assert QueryLog.objects.get().generated_sql == "SELECT telefono FROM conductor"


def test_off_topic_message_is_audited_without_a_query(admin_client, operador, monkeypatch):
    provider = FakeProvider(
        {llm.REWRITE: {"kind": "off_topic", "question": "", "clarification": ""}}
    )
    monkeypatch.setattr(profiles, "build_provider", lambda *args: provider)

    post(admin_client, operador, "hola")

    log = QuestionLog.objects.get()
    assert log.outcome == QuestionLog.Outcome.NO_QUERY and not log.queries.exists()
    assert ModelUsage.objects.count() == 1


def test_audit_can_be_filtered_by_origin(admin_client, operador):
    post(admin_client, operador, "SELECT nombre FROM conductor", "sql")

    playground = admin_client.get("/panel/audit/?channel=playground", headers=HTMX).content.decode()
    chat = admin_client.get("/panel/audit/?channel=chat", headers=HTMX).content.decode()

    assert "panel:admin" in playground and "panel:admin" not in chat


# --- Perfil de modelos (spec `llm`) --------------------------------------------------------


def test_scenario_client_without_profile_uses_the_default(operador):
    profile = profiles.profile_for("centro-control")

    assert dict(profile.models) == DEFAULT_MODELS and profile.rows_can_leave is False


def test_scenario_two_clients_two_profiles(operador):
    other = Client.objects.create(name="Portal", slug="portal")
    ModelProfile.objects.create(client=other, generate_sql_model="otro-modelo", rows_can_leave=True)
    ModelProfile.objects.create(client=None, generate_sql_model="modelo-por-defecto")

    assert profiles.profile_for("portal").model_for(llm.GENERATE_SQL) == "otro-modelo"
    assert profiles.profile_for("portal").rows_can_leave is True
    assert (
        profiles.profile_for("centro-control").model_for(llm.GENERATE_SQL) == "modelo-por-defecto"
    )


def test_scenario_profile_change_applies_to_the_next_question(operador):
    row = ModelProfile.objects.create(client=operador.client)
    before = profiles.profile_for("centro-control").model_for(llm.ANSWER)
    row.answer_model = "modelo-nuevo"
    row.save()

    assert before == DEFAULT_MODELS["answer"]
    assert profiles.profile_for("centro-control").model_for(llm.ANSWER) == "modelo-nuevo"


def test_scenario_rows_leave_only_when_the_client_allows_it(admin_client, operador, fake):
    post(admin_client, operador, "cuantos choferes hay")
    assert llm.ANSWER not in fake.tasks_called()

    ModelProfile.objects.create(client=operador.client, rows_can_leave=True)
    html = post(admin_client, operador, "cuantos choferes hay").content.decode()

    assert llm.ANSWER in fake.tasks_called() and "Hay 3 conductores." in html


def test_provider_key_is_read_from_the_environment_and_never_stored(operador, monkeypatch):
    monkeypatch.setenv("MI_CLAVE_DE_MODELOS", "sk-secreta")
    ModelProfile.objects.create(client=operador.client, api_key_env_var="MI_CLAVE_DE_MODELOS")

    provider = profiles.profile_for("centro-control").provider

    assert provider.name == "anthropic"
    assert "sk-secreta" not in str(list(ModelProfile.objects.values()))


# --- Catálogo desde los archivos del proyecto ---------------------------------------------


def test_scenario_invalid_catalog_makes_the_source_fail(
    admin_client, operador, fake, settings, tmp_path
):
    folder = tmp_path / "extranet"
    folder.mkdir()
    (folder / "operaciones.yaml").write_text(
        "tables:\n  conductor:\n    columns:\n      columna_que_no_existe: x\n", encoding="utf-8"
    )
    settings.GLYPH_CATALOG_DIR = tmp_path

    html = post(admin_client, operador, "cuantos choferes hay").content.decode()

    assert "Fallida" in html and "No pude responder en este momento" in html
    assert fake.requests == []


def test_catalog_descriptions_reach_the_model(admin_client, operador, fake, settings, tmp_path):
    folder = tmp_path / "extranet"
    folder.mkdir()
    (folder / "operaciones.yaml").write_text(
        "tables:\n  conductor:\n    description: Choferes de la flota.\n"
        "    columns:\n      telefono: Celular personal.\n",
        encoding="utf-8",
    )
    settings.GLYPH_CATALOG_DIR = tmp_path

    post(admin_client, operador, "cuantos choferes hay")

    system = fake.last(llm.GENERATE_SQL).system
    assert "Choferes de la flota." in system and "Celular" not in system


# --- Avance en vivo (playground_stream) -----------------------------------------------------

STREAM_URL = "/panel/playground/stream/"


def stream(client, role, text, mode="question"):
    """Las líneas JSON que manda el servidor, ya leídas."""
    response = client.post(STREAM_URL, {"role": role.pk, "mode": mode, "text": text})
    assert response["Content-Type"] == "application/x-ndjson"
    body = b"".join(response.streaming_content).decode()
    return [json.loads(line) for line in body.splitlines() if line]


def test_stream_tells_each_step_and_ends_with_the_result(admin_client, operador, fake):
    lines = stream(admin_client, operador, "cuantos choferes hay")

    steps = [line["step"]["name"] for line in lines if "step" in line]
    assert steps == [
        "Reescribir la pregunta", "Elegir fuente y tablas", "Generar el SQL",
        "Validar y ejecutar", "Redactar la respuesta",
    ]  # fmt: skip
    # El detalle de cada paso viaja con él: así se ve el SQL antes de que termine.
    generated = next(
        line["step"] for line in lines if line.get("step", {}).get("name") == "Generar el SQL"
    )
    assert generated["detail"] == "SELECT count(*) AS total FROM conductor"
    assert "html" in lines[-1] and "<td>3</td>" in lines[-1]["html"]
    assert QuestionLog.objects.get().channel == QuestionLog.Channel.PLAYGROUND


def test_stream_keeps_the_conversation(admin_client, operador, fake):
    stream(admin_client, operador, "cuantos choferes hay")
    stream(admin_client, operador, "¿y activos?")

    sent = fake.last(llm.REWRITE).messages[0].content
    assert "cuantos choferes hay" in sent and "¿y activos?" in sent


def test_stream_sql_has_no_model_steps(admin_client, operador):
    lines = stream(admin_client, operador, "SELECT nombre FROM conductor ORDER BY id", mode="sql")

    assert len(lines) == 1 and "Ana" in lines[0]["html"]


def test_stream_invalid_form_returns_the_errors(admin_client, operador):
    lines = stream(admin_client, operador, "")

    assert "Este campo es obligatorio" in lines[0]["html"] and not QuestionLog.objects.exists()
