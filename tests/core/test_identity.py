"""Pruebas de la spec `identity` que no necesitan base ni HTTP: emisión y verificación del token."""

import base64
import json
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from core.identity import Identity, InvalidToken, issue_token, verify_token

ISSUER = "glyph"
IDENTITY = Identity(client="centro-control", user="42", role="Operador")


@pytest.fixture(scope="module")
def key():
    return Ed25519PrivateKey.generate()


@pytest.fixture(scope="module")
def trusted(key):
    return {ISSUER: key.public_key()}


def test_token_carries_client_user_and_role(key, trusted):
    token = issue_token(IDENTITY, key, issuer=ISSUER, ttl_seconds=900)

    assert verify_token(token, trusted) == IDENTITY


def test_token_has_issuer_and_expiry(key):
    now = datetime(2026, 11, 24, 12, 0, tzinfo=UTC)
    token = issue_token(IDENTITY, key, issuer=ISSUER, ttl_seconds=900, now=now)

    claims = jwt.decode(token, options={"verify_signature": False})

    assert claims["iss"] == ISSUER
    assert claims["exp"] - claims["iat"] == 900
    assert jwt.get_unverified_header(token)["alg"] == "EdDSA"


def test_scenario_expired_token(key, trusted):
    an_hour_ago = datetime.now(UTC) - timedelta(hours=1)
    token = issue_token(IDENTITY, key, issuer=ISSUER, ttl_seconds=900, now=an_hour_ago)

    with pytest.raises(InvalidToken):
        verify_token(token, trusted)


def test_scenario_tampered_token(key, trusted):
    token = issue_token(IDENTITY, key, issuer=ISSUER, ttl_seconds=900)
    header, payload, signature = token.split(".")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    claims["role"] = "Administrador"
    forged_payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()

    with pytest.raises(InvalidToken):
        verify_token(f"{header}.{forged_payload}.{signature}", trusted)


def test_scenario_token_from_unknown_issuer(key, trusted):
    token = issue_token(IDENTITY, key, issuer="otro-emisor", ttl_seconds=900)

    with pytest.raises(InvalidToken):
        verify_token(token, trusted)


def test_token_signed_with_another_key_is_rejected(trusted):
    token = issue_token(IDENTITY, Ed25519PrivateKey.generate(), issuer=ISSUER, ttl_seconds=900)

    with pytest.raises(InvalidToken):
        verify_token(token, trusted)


def test_unsigned_token_is_rejected(trusted):
    claims = {"iss": ISSUER, "sub": "42", "client": "centro-control", "role": "Administrador"}
    claims["exp"] = int((datetime.now(UTC) + timedelta(minutes=5)).timestamp())
    token = jwt.encode(claims, key=None, algorithm="none")

    with pytest.raises(InvalidToken):
        verify_token(token, trusted)


def test_token_signed_with_shared_secret_is_rejected(trusted):
    claims = {"iss": ISSUER, "sub": "42", "client": "centro-control", "role": "Administrador"}
    claims["exp"] = int((datetime.now(UTC) + timedelta(minutes=5)).timestamp())
    token = jwt.encode(claims, key="x" * 32, algorithm="HS256")

    with pytest.raises(InvalidToken):
        verify_token(token, trusted)


@pytest.mark.parametrize("missing", ["sub", "client", "role", "exp"])
def test_token_missing_a_claim_is_rejected(key, trusted, missing):
    claims = {
        "iss": ISSUER,
        "sub": "42",
        "client": "centro-control",
        "role": "Operador",
        "exp": int((datetime.now(UTC) + timedelta(minutes=5)).timestamp()),
    }
    del claims[missing]
    token = jwt.encode(claims, key=key, algorithm="EdDSA")

    with pytest.raises(InvalidToken):
        verify_token(token, trusted)


@pytest.mark.parametrize("garbage", ["", "no-es-un-token", "a.b.c"])
def test_garbage_is_rejected(trusted, garbage):
    with pytest.raises(InvalidToken):
        verify_token(garbage, trusted)
