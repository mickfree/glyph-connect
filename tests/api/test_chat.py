"""Pruebas de la spec `chat-api`: `POST /api/chat` y las conversaciones."""

import json
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from apps.audit.models import QuestionLog
from apps.conversations.models import Conversation, Message
from apps.llm import profiles
from apps.llm.models import ModelProfile
from apps.permissions.models import TablePermission
from apps.sources.models import DataSource, SourceColumn, SourceTable
from core import llm, pipeline, secrets
from core.llm.fake import FakeProvider
from tests.core.test_execution import (  # noqa: F401  (fixtures de la base de pruebas)
    PASSWORD,
    postgres_source,
)

pytestmark = pytest.mark.django_db

URL = "/api/chat"
JSON = "application/json"


@pytest.fixture
def operador_ve_conductor(centro, postgres_source, settings):  # noqa: F811
    """El rol Operador de Centro de Control ve `conductor` (sin teléfono) en la base de pruebas."""
    settings.GLYPH_SECRETS_KEYS = [secrets.generate_key()]
    source = DataSource(
        name="extranet", engine="postgres", host=postgres_source.host, port=postgres_source.port,
        database=postgres_source.database, username=postgres_source.username,
    )  # fmt: skip
    source.set_password(PASSWORD)
    source.save()
    centro.sources.add(source)
    table = SourceTable.objects.create(source=source, name="conductor")
    columns = [
        SourceColumn.objects.create(table=table, name=n) for n in ("id", "nombre", "telefono")
    ]
    permission = TablePermission.objects.create(role=centro.roles.get(name="Operador"), table=table)
    permission.columns.set(columns[:2])
    return centro


@pytest.fixture
def fake(monkeypatch):
    provider = FakeProvider(
        {
            llm.REWRITE: {
                "kind": "data",
                "question": "¿Cuántos conductores hay?",
                "clarification": "",
            },
            llm.SELECT_TABLES: {"status": "ok", "source": "extranet", "tables": ["conductor"]},
            llm.GENERATE_SQL: {"sql": "SELECT id, nombre FROM conductor ORDER BY id"},
            llm.ANSWER: "Hay 3 conductores: Ana, Luis y Rosa.",
        }
    )
    monkeypatch.setattr(profiles, "build_provider", lambda *args: provider)
    return provider


def token_for(client, centro, bearer, user="42", role="Operador") -> str:
    response = client.post(
        "/api/token", {"user_id": user, "role": role}, content_type=JSON,
        headers=bearer(centro.plain_credential),
    )  # fmt: skip
    return response.json()["token"]


def events(response) -> list[tuple[str, dict]]:
    """Los eventos SSE de la respuesta, como (nombre, datos)."""
    assert response["Content-Type"] == "text/event-stream"
    body = b"".join(response.streaming_content).decode()
    parsed = []
    for block in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        parsed.append((lines["event"], json.loads(lines["data"])))
    return parsed


def ask(client, token, message, conversation_id=None, **headers):
    body = {"message": message}
    if conversation_id:
        body["conversation_id"] = conversation_id
    return client.post(
        URL, body, content_type=JSON, headers={"Authorization": f"Bearer {token}", **headers}
    )


# --- Requirement: Envío de un mensaje -------------------------------------------------------


def test_scenario_message_without_token(client, fake):
    response = client.post(URL, {"message": "hola"}, content_type=JSON)

    assert response.status_code == 401 and fake.requests == []


@pytest.mark.parametrize("message", ["", "   ", "x" * 1001])
def test_scenario_empty_or_too_long_message(client, centro, bearer, fake, message):
    response = ask(client, token_for(client, centro, bearer), message)

    assert response.status_code == 422 and fake.requests == []


def test_scenario_origin_not_allowed(client, centro, bearer, fake):
    token = token_for(client, centro, bearer)

    response = ask(client, token, "hola", Origin="https://otro.ejemplo.pe")

    assert response.status_code == 403 and fake.requests == []


# --- Requirement: Respuesta en streaming y datos de la respuesta ----------------------------


def test_scenario_answered_question(client, operador_ve_conductor, bearer, fake):
    token = token_for(client, operador_ve_conductor, bearer)

    received = events(ask(client, token, "cuantos choferes hay"))

    names = [name for name, _ in received]
    assert names[0] == "conversation" and names[-2:] == ["answer", "done"]
    assert "progress" in names
    # Sin perfil que deje salir las filas, la respuesta es la frase fija y la tabla.
    assert dict(received)["answer"]["text"] == pipeline.MSG_TABLE
    done = received[-1][1]
    assert done["outcome"] == "answered"
    # Solo las columnas que el rol puede ver.
    assert done["columns"] == ["id", "nombre"]
    assert done["rows"] == [[1, "Ana"], [2, "Luis"], [3, "Rosa"]]
    assert QuestionLog.objects.get(pk=done["question_id"]).channel == QuestionLog.Channel.CHAT


def test_progress_never_reveals_sql_or_tables(client, operador_ve_conductor, bearer, fake):
    token = token_for(client, operador_ve_conductor, bearer)

    received = events(ask(client, token, "cuantos choferes hay"))

    progress = json.dumps([data for name, data in received if name == "progress"])
    for secret in ("SELECT", "conductor", "extranet"):
        assert secret not in progress


def test_scenario_user_closes_the_window(client, operador_ve_conductor, bearer, fake):
    token = token_for(client, operador_ve_conductor, bearer)
    response = ask(client, token, "cuantos choferes hay")

    next(iter(response.streaming_content))  # Solo el primer evento...
    # ...y el navegador corta la conexión. `_iterator` es el envoltorio del cliente de pruebas:
    # cerrarlo es lo que hace el servidor cuando el navegador se va.
    response._iterator.close()

    log = QuestionLog.objects.get()
    assert log.outcome == "answered" and log.channel == QuestionLog.Channel.CHAT
    assert Message.objects.count() == 2


def test_rejected_question_has_no_rows(client, operador_ve_conductor, bearer, fake):
    fake._replies[llm.GENERATE_SQL] = [{"sql": "SELECT telefono FROM conductor"}]
    fake._replies[llm.FIX_SQL] = [{"sql": "SELECT telefono FROM conductor"}]
    token = token_for(client, operador_ve_conductor, bearer)

    received = events(ask(client, token, "telefonos de los choferes"))

    done = received[-1][1]
    assert done["outcome"] == "rejected" and done["rows"] == [] and done["columns"] == []


# --- Requirement: Conversación --------------------------------------------------------------


def test_follow_up_continues_the_conversation(client, operador_ve_conductor, bearer, fake):
    token = token_for(client, operador_ve_conductor, bearer)
    first = events(ask(client, token, "cuantos choferes hay"))
    conversation_id = first[0][1]["id"]

    second = events(ask(client, token, "¿y activos?", conversation_id))

    assert second[0][1]["id"] == conversation_id
    sent = fake.last(llm.REWRITE).messages[0].content
    assert "cuantos choferes hay" in sent and "¿y activos?" in sent
    assert Conversation.objects.get().messages.count() == 4


def test_scenario_conversation_of_another_user(client, operador_ve_conductor, bearer, fake):
    mine = events(ask(client, token_for(client, operador_ve_conductor, bearer), "hola"))
    conversation_id = mine[0][1]["id"]
    fake.requests.clear()

    other = token_for(client, operador_ve_conductor, bearer, user="43")
    response = ask(client, other, "¿y activos?", conversation_id)

    assert response.status_code == 404 and fake.requests == []


def test_scenario_role_changes(operador_ve_conductor):
    conversation = Conversation.objects.create(client="centro-control", user="42")
    answered = pipeline.PipelineResult(pipeline.ANSWERED, "Hay 3 conductores.", "¿cuántos?")
    conversation.add_exchange("Administrador", "¿cuántos?", answered, None)

    # Con el rol nuevo, lo que respondió el anterior no se reenvía al modelo.
    assert conversation.history("Operador") == []
    assert len(conversation.history("Administrador")) == 2


def test_failed_answers_are_not_context(operador_ve_conductor):
    conversation = Conversation.objects.create(client="centro-control", user="42")
    failed = pipeline.PipelineResult(pipeline.FAILED, pipeline.MSG_UNAVAILABLE, "¿cuántos?")
    conversation.add_exchange("Operador", "¿cuántos?", failed, None)

    assert conversation.history("Operador") == [] and conversation.messages.count() == 2


# --- Requirement: Lo que se guarda de una conversación --------------------------------------


def test_scenario_answer_with_personal_data_keeps_only_text(
    client, operador_ve_conductor, bearer, fake
):
    # Con un perfil que deja salir las filas, el modelo redacta con los nombres.
    ModelProfile.objects.create(rows_can_leave=True)
    token = token_for(client, operador_ve_conductor, bearer)

    events(ask(client, token, "cuantos choferes hay"))

    stored = " ".join(Message.objects.values_list("content", flat=True))
    assert "Hay 3 conductores" in stored
    # La tabla (los nombres que vinieron como filas) no se guarda como tal.
    assert "[1, " not in stored and "Rosa'" not in stored


def test_purge_removes_only_stale_conversations(centro):
    old = Conversation.objects.create(client="centro-control", user="42")
    Conversation.objects.filter(pk=old.pk).update(updated_at=timezone.now() - timedelta(days=31))
    recent = Conversation.objects.create(client="centro-control", user="42")

    call_command("purge_conversations", verbosity=0)

    assert list(Conversation.objects.values_list("pk", flat=True)) == [recent.pk]
