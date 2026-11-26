"""Pruebas del cifrado de secretos (spec `execution`, cambio `source-credentials`)."""

import pytest

from core import secrets

KEY = secrets.generate_key()
OTHER_KEY = secrets.generate_key()
PASSWORD = "clave-Sup3rSecreta ñ"


def test_scenario_stored_value_is_not_the_plaintext():
    token = secrets.encrypt(PASSWORD, [KEY])

    assert PASSWORD not in token
    assert secrets.decrypt(token, [KEY]) == PASSWORD


def test_same_password_encrypts_differently_each_time():
    assert secrets.encrypt(PASSWORD, [KEY]) != secrets.encrypt(PASSWORD, [KEY])


@pytest.mark.parametrize("keys", [[], [""], ["  "]])
def test_scenario_missing_key_names_the_variable(keys):
    with pytest.raises(secrets.NoSecretsKey) as raised:
        secrets.encrypt(PASSWORD, keys)

    assert secrets.KEY_VARIABLE in str(raised.value)


def test_invalid_key_is_reported_without_quoting_it():
    with pytest.raises(secrets.NoSecretsKey) as raised:
        secrets.encrypt(PASSWORD, ["esto-no-es-una-llave"])

    assert "esto-no-es-una-llave" not in str(raised.value)


def test_scenario_different_key_cannot_read():
    token = secrets.encrypt(PASSWORD, [KEY])

    with pytest.raises(secrets.UnreadableSecret) as raised:
        secrets.decrypt(token, [OTHER_KEY])

    assert secrets.KEY_VARIABLE in str(raised.value)
    assert token not in str(raised.value) and PASSWORD not in str(raised.value)


def test_tampered_value_cannot_be_read():
    token = secrets.encrypt(PASSWORD, [KEY])

    with pytest.raises(secrets.UnreadableSecret):
        secrets.decrypt(token[:-4] + "AAAA", [KEY])


def test_scenario_key_rotation():
    old = secrets.encrypt(PASSWORD, [KEY])

    # La llave nueva va primero y la anterior después: lo ya guardado se sigue leyendo.
    assert secrets.decrypt(old, [OTHER_KEY, KEY]) == PASSWORD

    rotated = secrets.reencrypt(old, [OTHER_KEY, KEY])

    # Tras volver a cifrar, basta la llave nueva y la anterior ya no sirve.
    assert secrets.decrypt(rotated, [OTHER_KEY]) == PASSWORD
    with pytest.raises(secrets.UnreadableSecret):
        secrets.decrypt(rotated, [KEY])
