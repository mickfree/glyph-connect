"""Autenticación de la API: credencial de cliente para el canje y token de chat para lo demás."""

from functools import lru_cache
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from ninja.errors import HttpError
from ninja.security import HttpBearer

from apps.audit.models import TokenExchangeFailure
from apps.audit.recorder import record_failed_exchange
from apps.clients.models import Client
from core.identity import Identity, InvalidToken, verify_token


@lru_cache(maxsize=4)
def _load_private_key(path: str) -> Ed25519PrivateKey:
    file = Path(path)
    if not file.exists():
        raise ImproperlyConfigured(
            f"Falta la clave de firma en {file}. Genérala con: manage.py generate_token_key"
        )
    key = serialization.load_pem_private_key(file.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ImproperlyConfigured(f"La clave de {file} no es Ed25519.")
    return key


def signing_key() -> Ed25519PrivateKey:
    return _load_private_key(str(settings.TOKEN_PRIVATE_KEY_FILE))


def trusted_issuers() -> dict[str, Ed25519PublicKey]:
    """Emisores cuyos tokens se aceptan. Por ahora, solo el propio Glyph."""
    return {settings.TOKEN_ISSUER: signing_key().public_key()}


class ClientCredentialAuth(HttpBearer):
    """Autentica al backend de un cliente por su credencial. Solo se usa en el canje de token."""

    def __call__(self, request) -> Client | None:
        client = super().__call__(request)
        if client is None:
            # Cubre también la petición sin credencial. La credencial enviada no se guarda.
            record_failed_exchange(request, TokenExchangeFailure.Reason.INVALID_CREDENTIAL)
        return client

    def authenticate(self, request, token: str) -> Client | None:
        return Client.from_credential(token)


class ChatTokenAuth(HttpBearer):
    """Autentica un mensaje por su token de chat y deja la identidad en `request.auth`.

    La identidad sale solo del token: nada del cuerpo ni de la URL la puede cambiar.
    """

    def authenticate(self, request, token: str) -> Identity | None:
        try:
            identity = verify_token(token, trusted_issuers())
        except InvalidToken:
            return None

        # El token es de vida corta, pero un cliente desactivado deja de servir al instante.
        client = Client.objects.filter(slug=identity.client, is_active=True).first()
        if client is None:
            return None

        origin = request.headers.get("Origin")
        if origin and origin not in client.origin_list:
            raise HttpError(403, "Origen no permitido para este cliente.")
        return identity
