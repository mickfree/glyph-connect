"""Entradas y salidas de la API."""

from uuid import UUID

from ninja import Schema
from pydantic import Field, field_validator

# Largo máximo de un mensaje de chat. Una pregunta de datos rara vez pasa de un par de líneas.
CHAT_MAX_LENGTH = 1000


class TokenRequest(Schema):
    """Lo que declara el backend del cliente al pedir un token para uno de sus usuarios."""

    user_id: str = Field(min_length=1, max_length=128)
    role: str = Field(min_length=1, max_length=80)


class TokenResponse(Schema):
    token: str
    expires_in: int


class IdentityResponse(Schema):
    client: str
    user: str
    role: str


class ErrorResponse(Schema):
    detail: str


class ChatRequest(Schema):
    message: str = Field(min_length=1, max_length=CHAT_MAX_LENGTH)
    # Vacío: empieza una conversación nueva. El evento `conversation` devuelve su id.
    conversation_id: UUID | None = None

    @field_validator("message")
    @classmethod
    def not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("El mensaje está vacío.")
        return value
