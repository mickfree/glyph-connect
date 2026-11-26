"""Identidad de un mensaje y su token de chat. No depende de Django.

La identidad (cliente, usuario, rol) sale únicamente de un token verificado.

Spec: openspec/changes/core-access-foundation/specs/identity/spec.md
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

# Solo firma asimétrica: quien verifica no puede emitir.
ALGORITHM = "EdDSA"
_REQUIRED_CLAIMS = ["exp", "iss", "sub", "client", "role"]


@dataclass(frozen=True)
class Identity:
    """Quién hace la pregunta. `role` es el nombre de rol tal como lo declaró el cliente."""

    client: str
    user: str
    role: str


class InvalidToken(Exception):
    """El token no se puede aceptar. El motivo no se expone a quien lo envió."""


def issue_token(
    identity: Identity,
    private_key: Ed25519PrivateKey,
    *,
    issuer: str,
    ttl_seconds: int,
    now: datetime | None = None,
) -> str:
    issued_at = now or datetime.now(UTC)
    claims = {
        "iss": issuer,
        "sub": identity.user,
        "client": identity.client,
        "role": identity.role,
        "iat": issued_at,
        "exp": issued_at + timedelta(seconds=ttl_seconds),
    }
    return jwt.encode(claims, private_key, algorithm=ALGORITHM)


def verify_token(token: str, trusted_issuers: Mapping[str, Ed25519PublicKey]) -> Identity:
    """Verifica firma, emisor y vencimiento, y devuelve la identidad.

    `trusted_issuers` asocia cada emisor de confianza con su clave pública. Hoy solo está el
    propio Glyph; aceptar otro emisor (por ejemplo, un servicio de autenticación central) es
    agregarlo a ese mapa.
    """
    try:
        # El emisor se lee sin verificar solo para elegir con qué clave verificar.
        issuer = jwt.decode(token, options={"verify_signature": False}).get("iss")
        public_key = trusted_issuers.get(issuer) if isinstance(issuer, str) else None
        if public_key is None:
            raise InvalidToken("emisor desconocido")

        claims = jwt.decode(
            token,
            public_key,
            algorithms=[ALGORITHM],
            issuer=issuer,
            options={"require": _REQUIRED_CLAIMS},
        )
    except jwt.PyJWTError as error:
        raise InvalidToken(str(error)) from error

    values = (claims["client"], claims["sub"], claims["role"])
    if not all(isinstance(value, str) and value for value in values):
        raise InvalidToken("identidad incompleta")
    return Identity(client=claims["client"], user=claims["sub"], role=claims["role"])
