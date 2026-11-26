"""Pruebas de la spec `identity` sobre la API. Cada prueba nombra el escenario que cubre."""

import jwt
import pytest
from django.contrib.admin.models import LogEntry

from apps.audit.models import TokenExchangeFailure
from apps.clients.models import Client

pytestmark = pytest.mark.django_db

JSON = "application/json"


def exchange(client, credential, body=None, **extra_headers):
    headers = {"Authorization": f"Bearer {credential}", **extra_headers}
    body = body or {"user_id": "42", "role": "Operador"}
    return client.post("/api/token", body, content_type=JSON, headers=headers)


# --- Requirement: Canje de token por un cliente registrado ---------------------------------


def test_scenario_successful_exchange(client, centro):
    response = exchange(client, centro.plain_credential)

    assert response.status_code == 200
    body = response.json()
    assert body["expires_in"] == 900
    claims = jwt.decode(body["token"], options={"verify_signature": False})
    assert (claims["client"], claims["sub"], claims["role"]) == ("centro-control", "42", "Operador")


def test_scenario_invalid_credential(client, centro):
    response = exchange(client, "glyph_credencial-que-no-existe")

    assert response.status_code == 401
    assert "token" not in response.json()


def test_exchange_without_credential(client, centro):
    response = client.post("/api/token", {"user_id": "42", "role": "Operador"}, content_type=JSON)

    assert response.status_code == 401


def test_scenario_role_not_registered_for_client(client, centro):
    response = exchange(client, centro.plain_credential, {"user_id": "42", "role": "Supervisor"})

    assert response.status_code == 403
    assert "token" not in response.json()


def test_role_of_another_client_is_not_accepted(client, centro):
    other = Client.objects.create(name="Portal", slug="portal")
    other.roles.create(name="Cliente")

    response = exchange(client, centro.plain_credential, {"user_id": "42", "role": "Cliente"})

    assert response.status_code == 403


def test_scenario_deactivated_client(client, centro):
    centro.is_active = False
    centro.save()

    response = exchange(client, centro.plain_credential)

    assert response.status_code == 401


def test_exchange_from_a_browser_is_rejected(client, centro):
    # El canje es de servidor a servidor: un navegador no debe tener la credencial.
    response = exchange(client, centro.plain_credential, Origin="http://localhost:5173")

    assert response.status_code == 403


@pytest.mark.parametrize("body", [{"role": "Operador"}, {"user_id": "", "role": "Operador"}])
def test_exchange_requires_a_user(client, centro, body):
    response = exchange(client, centro.plain_credential, body)

    assert response.status_code == 422


# --- Credencial de cliente -----------------------------------------------------------------


def test_credential_is_stored_only_as_a_hash(centro):
    stored = Client.objects.get(pk=centro.pk)

    assert centro.plain_credential.startswith("glyph_")
    assert stored.credential_hash != centro.plain_credential
    assert centro.plain_credential not in str(vars(stored))


def test_rotating_the_credential_invalidates_the_previous_one(client, centro):
    old = centro.plain_credential
    new = centro.rotate_credential()

    assert exchange(client, old).status_code == 401
    assert exchange(client, new).status_code == 200


def test_admin_action_shows_credential_once_and_logs_without_it(admin_client, centro):
    response = admin_client.post(
        "/admin/clients/client/",
        {"action": "generate_credential", "_selected_action": [centro.pk]},
        follow=True,
    )

    shown = [str(m) for m in response.context["messages"]]
    assert len(shown) == 1 and "glyph_" in shown[0]
    credential = next(word for word in shown[0].split() if word.startswith("glyph_"))
    assert Client.from_credential(credential) == centro

    entry = LogEntry.objects.get(object_id=str(centro.pk))
    assert "glyph_" not in entry.change_message


# --- Requirement: Token firmado y de vida corta --------------------------------------------


def test_scenario_valid_token_identifies_the_user(client, chat_token, bearer):
    response = client.get("/api/me", headers=bearer(chat_token))

    assert response.status_code == 200
    assert response.json() == {"client": "centro-control", "user": "42", "role": "Operador"}


def test_scenario_expired_token(client, centro, settings, bearer):
    settings.TOKEN_TTL_SECONDS = -60
    token = exchange(client, centro.plain_credential).json()["token"]

    assert client.get("/api/me", headers=bearer(token)).status_code == 401


def test_scenario_tampered_token(client, chat_token, bearer):
    header, payload, signature = chat_token.split(".")
    tampered = f"{header}.{payload[:-2]}AA.{signature}"

    assert client.get("/api/me", headers=bearer(tampered)).status_code == 401


def test_scenario_token_from_unknown_issuer(client, centro, settings, bearer):
    settings.TOKEN_ISSUER = "otro-emisor"
    token = exchange(client, centro.plain_credential).json()["token"]
    settings.TOKEN_ISSUER = "glyph"

    assert client.get("/api/me", headers=bearer(token)).status_code == 401


def test_token_of_a_deactivated_client_stops_working(client, centro, chat_token, bearer):
    centro.is_active = False
    centro.save()

    assert client.get("/api/me", headers=bearer(chat_token)).status_code == 401


# --- Requirement: La identidad sale solo del token -----------------------------------------


def test_scenario_request_cannot_change_the_role(client, chat_token, bearer):
    response = client.get(
        "/api/me?role=Administrador&client=portal&user=1", headers=bearer(chat_token)
    )

    assert response.json() == {"client": "centro-control", "user": "42", "role": "Operador"}


def test_credential_is_not_a_chat_token(client, centro, bearer):
    assert client.get("/api/me", headers=bearer(centro.plain_credential)).status_code == 401


def test_chat_token_is_not_a_credential(client, chat_token):
    assert exchange(client, chat_token).status_code == 401


# --- Requirement: Orígenes permitidos por cliente ------------------------------------------


def test_scenario_unregistered_origin(client, chat_token, bearer):
    response = client.get(
        "/api/me", headers={**bearer(chat_token), "Origin": "https://sitio-ajeno.com"}
    )

    assert response.status_code == 403
    assert "Access-Control-Allow-Origin" not in response


def test_scenario_registered_origin_without_token(client, centro):
    response = client.get("/api/me", headers={"Origin": "http://localhost:5173"})

    assert response.status_code == 401


def test_registered_origin_with_token(client, chat_token, bearer):
    response = client.get(
        "/api/me", headers={**bearer(chat_token), "Origin": "http://localhost:5173"}
    )

    assert response.status_code == 200
    assert response["Access-Control-Allow-Origin"] == "http://localhost:5173"


def test_origin_of_another_client_is_rejected(client, chat_token, bearer):
    Client.objects.create(name="Portal", slug="portal", allowed_origins="https://portal.ejemplo.pe")

    response = client.get(
        "/api/me", headers={**bearer(chat_token), "Origin": "https://portal.ejemplo.pe"}
    )

    assert response.status_code == 403


def test_preflight_from_registered_origin(client, centro):
    response = client.options(
        "/api/me",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )

    assert response.status_code == 204
    assert response["Access-Control-Allow-Origin"] == "http://localhost:5173"
    assert "Authorization" in response["Access-Control-Allow-Headers"]


def test_preflight_from_unregistered_origin(client, centro):
    response = client.options(
        "/api/me",
        headers={"Origin": "https://sitio-ajeno.com", "Access-Control-Request-Method": "GET"},
    )

    assert "Access-Control-Allow-Origin" not in response


# --- Spec `audit`: Registro de lo denegado (canje fallido) ---------------------------------


def test_scenario_failed_exchange_is_audited_without_the_credential(client, centro):
    sent = "glyph_credencial-robada-o-inventada"
    client.post(
        "/api/token",
        {"user_id": "42", "role": "Operador"},
        content_type=JSON,
        headers={"Authorization": f"Bearer {sent}"},
        REMOTE_ADDR="203.0.113.9",
    )

    failure = TokenExchangeFailure.objects.get()
    assert failure.reason == "invalid_credential"
    assert failure.remote_addr == "203.0.113.9"
    assert failure.created_at is not None
    assert sent not in str(vars(failure))


def test_exchange_without_credential_is_audited(client, centro):
    client.post("/api/token", {"user_id": "42", "role": "Operador"}, content_type=JSON)

    assert TokenExchangeFailure.objects.get().reason == "invalid_credential"


def test_exchange_with_unregistered_role_is_audited(client, centro):
    exchange(client, centro.plain_credential, {"user_id": "42", "role": "Supervisor"})

    failure = TokenExchangeFailure.objects.get()
    assert (failure.reason, failure.client, failure.user, failure.role) == (
        "role_not_registered",
        "centro-control",
        "42",
        "Supervisor",
    )
    assert centro.plain_credential not in str(vars(failure))


def test_exchange_from_a_browser_is_audited_with_its_origin(client, centro):
    exchange(client, centro.plain_credential, Origin="https://sitio-ajeno.com")

    failure = TokenExchangeFailure.objects.get()
    assert (failure.reason, failure.origin) == ("browser_origin", "https://sitio-ajeno.com")


def test_successful_exchange_leaves_no_failure(client, centro):
    exchange(client, centro.plain_credential)

    assert not TokenExchangeFailure.objects.exists()
