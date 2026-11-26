"""Ajustes comunes a todas las pruebas."""

import pytest
from django.core.cache import cache

from core import llm
from core.llm.fake import FakeProvider


@pytest.fixture(autouse=True)
def no_model_lists_from_the_network(monkeypatch):
    """La lista de modelos del panel nunca se pide a un proveedor real en las pruebas.

    Por defecto el proveedor «no responde», que es lo mismo que pasa sin red: los campos de
    modelo quedan como texto. Las pruebas que necesiten una lista usan `offer_models`.
    """
    cache.clear()
    monkeypatch.setattr(
        "apps.llm.available.build_provider",
        lambda name, api_key, variable: FakeProvider(models=llm.LLMUnavailable("sin red")),
    )
    yield
    cache.clear()


@pytest.fixture
def offer_models(monkeypatch):
    """Hace que el proveedor ofrezca estos modelos. Devuelve las claves con que se pidió."""
    keys: list[str] = []

    def offer(*models: str):
        def build(name, api_key, variable):
            keys.append(api_key)
            return FakeProvider(models=list(models))

        monkeypatch.setattr("apps.llm.available.build_provider", build)
        return keys

    return offer
