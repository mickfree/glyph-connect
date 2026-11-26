"""Modelos que ofrece el proveedor con una clave, para elegirlos de una lista en el panel.

La lista se pide al proveedor y se guarda unos minutos en la caché: la usan tanto el formulario
al cargar los campos como la validación al guardar, y no hace falta llamar dos veces.
"""

import hashlib

from django.core.cache import cache

from core import llm

from .models import KEY_VARIABLES
from .profiles import build_provider

CACHE_SECONDS = 600


def available_models(provider: str, api_key: str) -> list[llm.ModelInfo]:
    """Lanza `llm.LLMError` (o `LLMUnavailable`) si el proveedor no la entrega."""
    # La clave nunca va a la caché en claro: solo una huella para separar una clave de otra.
    fingerprint = hashlib.sha256(api_key.encode()).hexdigest()[:16]
    cache_key = f"glyph:llm-models:{provider}:{fingerprint}"
    models = cache.get(cache_key)
    if models is None:
        models = build_provider(provider, api_key, KEY_VARIABLES[provider]).list_models()
        cache.set(cache_key, models, CACHE_SECONDS)
    return models
