"""Rutas HTTP de Glyph. Esta capa es delgada: valida, arma la identidad y delega en core/."""

from django.conf import settings
from ninja import NinjaAPI
from ninja.errors import HttpError

from apps.audit.models import TokenExchangeFailure
from apps.audit.recorder import record_failed_exchange
from apps.conversations.models import Conversation
from apps.permissions.models import Role
from core.identity import Identity, issue_token

from .auth import ChatTokenAuth, ClientCredentialAuth, signing_key
from .chat import chat_response
from .schemas import ChatRequest, ErrorResponse, IdentityResponse, TokenRequest, TokenResponse

api = NinjaAPI(title="Glyph", version="0.1.0")


@api.get("/health")
def health(request) -> dict[str, str]:
    """Responde sin tocar la base: sirve para saber si el proceso está vivo."""
    return {"status": "ok"}


@api.post(
    "/token",
    auth=ClientCredentialAuth(),
    response={200: TokenResponse, 403: ErrorResponse},
)
def exchange_token(request, payload: TokenRequest):
    """Canje de token: el backend de un cliente pide un token de chat para uno de sus usuarios.

    Es una llamada de servidor a servidor. El navegador nunca debe tener la credencial.
    """
    client = request.auth
    attempt = {"client": client.slug, "user": payload.user_id, "role": payload.role}
    if request.headers.get("Origin"):
        record_failed_exchange(request, TokenExchangeFailure.Reason.BROWSER_ORIGIN, **attempt)
        raise HttpError(403, "El canje de token solo se admite de servidor a servidor.")
    if not Role.objects.filter(client=client, name=payload.role).exists():
        record_failed_exchange(request, TokenExchangeFailure.Reason.ROLE_NOT_REGISTERED, **attempt)
        raise HttpError(403, "El rol no está registrado para este cliente.")

    identity = Identity(client=client.slug, user=payload.user_id, role=payload.role)
    token = issue_token(
        identity,
        signing_key(),
        issuer=settings.TOKEN_ISSUER,
        ttl_seconds=settings.TOKEN_TTL_SECONDS,
    )
    return {"token": token, "expires_in": settings.TOKEN_TTL_SECONDS}


@api.get("/me", auth=ChatTokenAuth(), response=IdentityResponse)
def me(request):
    """Devuelve la identidad con la que Glyph atendería un mensaje enviado con este token."""
    identity: Identity = request.auth
    return {"client": identity.client, "user": identity.user, "role": identity.role}


@api.post("/chat", auth=ChatTokenAuth(), response={404: ErrorResponse})
def chat(request, payload: ChatRequest):
    """Una pregunta del usuario del token. Responde en streaming: ver `api/chat.py`.

    Quién pregunta y con qué rol sale solo del token. `conversation_id` continúa una
    conversación del mismo usuario; si no es suya, se responde igual que si no existiera.
    """
    identity: Identity = request.auth
    if payload.conversation_id is None:
        conversation = Conversation.objects.create(client=identity.client, user=identity.user)
    else:
        conversation = Conversation.objects.filter(
            pk=payload.conversation_id, client=identity.client, user=identity.user
        ).first()
        if conversation is None:
            raise HttpError(404, "Conversación no encontrada.")
    return chat_response(identity, payload.message, conversation)
