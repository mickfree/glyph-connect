import pytest
from django.core.management import call_command

from apps.clients.models import Client
from apps.permissions.models import Role


@pytest.fixture(autouse=True)
def token_key(settings, tmp_path):
    """Cada prueba firma con una clave propia y temporal, nunca con la del entorno."""
    settings.TOKEN_PRIVATE_KEY_FILE = tmp_path / "token_private.pem"
    call_command("generate_token_key", verbosity=0)


@pytest.fixture
def centro(db):
    """Centro de Control con el rol Operador, un origen registrado y su credencial en claro."""
    client = Client.objects.create(
        name="Centro de Control",
        slug="centro-control",
        allowed_origins="http://localhost:5173\nhttps://control.ejemplo.pe",
    )
    Role.objects.create(client=client, name="Operador")
    Role.objects.create(client=client, name="Administrador")
    client.plain_credential = client.rotate_credential()
    return client


@pytest.fixture
def bearer():
    def build(value: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {value}"}

    return build


@pytest.fixture
def chat_token(client, centro, bearer):
    """Token de chat del usuario 42 con rol Operador, obtenido por el canje real."""
    response = client.post(
        "/api/token",
        {"user_id": "42", "role": "Operador"},
        content_type="application/json",
        headers=bearer(centro.plain_credential),
    )
    assert response.status_code == 200, response.content
    return response.json()["token"]
