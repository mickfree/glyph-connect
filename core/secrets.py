"""Cifrado de valores secretos que se guardan en la base de Glyph (claves de las fuentes).

No depende de Django: recibe las llaves como datos. La primera llave cifra; todas descifran, lo
que permite rotar la llave sin dejar de leer lo ya guardado.

Spec: openspec/changes/source-credentials/specs/execution/spec.md
"""

from __future__ import annotations

from collections.abc import Sequence

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

# Nombre de la variable de entorno de la llave, para nombrarla en los mensajes.
KEY_VARIABLE = "GLYPH_SECRETS_KEY"


class SecretsError(Exception):
    """Base de los errores de cifrado. Su texto nunca contiene el secreto ni la llave."""


class NoSecretsKey(SecretsError):
    """No hay llave configurada, o alguna no tiene el formato de una llave."""


class UnreadableSecret(SecretsError):
    """El valor guardado no se puede descifrar con las llaves configuradas."""


def generate_key() -> str:
    return Fernet.generate_key().decode()


def encrypt(plaintext: str, keys: Sequence[str]) -> str:
    """Cifra con la primera llave."""
    return _cipher(keys).encrypt(plaintext.encode()).decode()


def decrypt(token: str, keys: Sequence[str]) -> str:
    """Descifra con cualquiera de las llaves."""
    try:
        return _cipher(keys).decrypt(token.encode()).decode()
    except InvalidToken:
        raise UnreadableSecret(
            f"El valor se cifró con una llave que no está en {KEY_VARIABLE}."
        ) from None


def reencrypt(token: str, keys: Sequence[str]) -> str:
    """Vuelve a cifrar con la primera llave un valor cifrado con cualquiera de ellas."""
    return encrypt(decrypt(token, keys), keys)


def _cipher(keys: Sequence[str]) -> MultiFernet:
    keys = [key.strip() for key in keys if key and key.strip()]
    if not keys:
        raise NoSecretsKey(f"Falta la variable de entorno {KEY_VARIABLE}.")
    try:
        return MultiFernet([Fernet(key.encode()) for key in keys])
    except ValueError:
        # No se incluye el texto del error original: podría citar la llave.
        raise NoSecretsKey(
            f"{KEY_VARIABLE} no es una llave válida. Genera una con "
            "`python manage.py generate_secrets_key`."
        ) from None
