"""Arma el perfil de modelos de un cliente como datos simples para `core.pipeline`."""

import os

from django.conf import settings

from core import llm, secrets

from .models import DEFAULT_MODELS, DEFAULT_PROVIDER, KEY_VARIABLES, ModelProfile


def profile_row(client_slug: str) -> ModelProfile | None:
    """El perfil propio del cliente o, si no tiene, el perfil por defecto. None: el de fábrica."""
    return (
        ModelProfile.objects.filter(client__slug=client_slug).first()
        or ModelProfile.objects.filter(client__isnull=True).first()
    )


def profile_for(client_slug: str) -> llm.ModelProfile:
    """Perfil con el que se atiende una pregunta de ese cliente.

    Se lee de la base en cada pregunta: un cambio en el panel aplica a la siguiente, sin
    reiniciar. Cada llamada devuelve un perfil nuevo, con su propia cuenta de consumo.
    """
    row = profile_row(client_slug)
    if row is None:
        variable = KEY_VARIABLES[DEFAULT_PROVIDER]
        provider = build_provider(DEFAULT_PROVIDER, os.environ.get(variable, ""), variable)
        return llm.ModelProfile(provider=provider, models=dict(DEFAULT_MODELS))
    try:
        provider = build_provider(row.provider, row.api_key(), row.key_variable)
    except secrets.SecretsError as error:
        provider = _Broken(row.provider, f"No se pudo leer la clave de API guardada: {error}")
    return llm.ModelProfile(
        provider=provider, models=row.models_by_task, rows_can_leave=row.rows_can_leave
    )


def build_provider(name: str, api_key: str, key_variable: str) -> llm.Provider:
    """Crea el proveedor con su clave. Sin clave, uno que falla nombrando la variable que falta."""
    if not api_key:
        return _Broken(
            name,
            f"Falta la clave de API de '{name}': escríbela en el panel (Modelos) o define la "
            f"variable de entorno {key_variable}.",
        )
    timeout = settings.GLYPH_LLM_TIMEOUT_SECONDS
    # Cada SDK se importa aquí para cargarlo solo cuando hace falta.
    if name == "anthropic":
        from core.llm.anthropic_provider import AnthropicProvider

        return AnthropicProvider(api_key, timeout=timeout)
    if name == "gemini":
        from core.llm.gemini_provider import GeminiProvider

        return GeminiProvider(api_key, timeout=timeout)
    raise ValueError(f"Proveedor de modelos desconocido: {name}")


class _Broken:
    """Proveedor que no se pudo configurar: falla al primer uso con el motivo."""

    def __init__(self, name: str, reason: str) -> None:
        self.name, self._reason = name, reason

    def complete(self, request: llm.LLMRequest) -> llm.LLMResponse:
        raise llm.LLMError(self._reason)

    def list_models(self) -> list[llm.ModelInfo]:
        raise llm.LLMError(self._reason)
