"""Proveedor Anthropic (Claude) detrás de la interfaz de `core.llm`.

Es el único módulo que importa el SDK de Anthropic. Los reintentos los hace `core.llm.call`,
no el SDK, para que el límite sea uno solo.
"""

from __future__ import annotations

from typing import Any

import anthropic

from .base import (
    DEFAULT_TIMEOUT_SECONDS,
    LLMBadOutput,
    LLMError,
    LLMRefused,
    LLMRequest,
    LLMResponse,
    LLMUnavailable,
    ModelInfo,
)

# Modelos que aceptan el relevo automático a otro modelo cuando se niegan a responder.
_FALLBACK_MODELS = {
    "claude-opus-5-5",
    "claude-opus-5",
    "claude-sonnet-5-5",
    "claude-fable-5-2",
    "claude-fable-5-1",
}
_FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, api_key: str, *, timeout: float = DEFAULT_TIMEOUT_SECONDS) -> None:
        self._client = anthropic.Anthropic(api_key=api_key, timeout=timeout, max_retries=0)

    def complete(self, request: LLMRequest) -> LLMResponse:
        params: dict[str, Any] = {
            "model": request.model,
            "max_tokens": request.max_tokens,
            "system": request.system,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
        }
        output_config: dict[str, Any] = {}
        if request.effort:
            output_config["effort"] = request.effort
        if request.schema is not None:
            output_config["format"] = {"type": "json_schema", "schema": dict(request.schema)}
        if output_config:
            params["output_config"] = output_config

        try:
            if request.model in _FALLBACK_MODELS:
                response = self._client.beta.messages.create(
                    betas=[_FALLBACK_BETA], fallbacks="default", **params
                )
            else:
                response = self._client.messages.create(**params)
        except (anthropic.RateLimitError, anthropic.APIConnectionError) as error:
            # APITimeoutError es una APIConnectionError.
            raise LLMUnavailable(f"{type(error).__name__}") from None
        except anthropic.APIStatusError as error:
            if error.status_code >= 500 or error.status_code in (408, 409):
                raise LLMUnavailable(f"HTTP {error.status_code}") from None
            # 400, 401, 403, 404: configuración o petición incorrecta. No se reintenta.
            raise LLMError(f"HTTP {error.status_code}: {error.message}") from None

        if response.stop_reason == "refusal":
            raise LLMRefused("El modelo se negó a responder.")
        if response.stop_reason == "max_tokens":
            raise LLMBadOutput("La respuesta se cortó por el máximo de tokens.")
        text = next((block.text for block in response.content if block.type == "text"), "")
        return LLMResponse(
            text=text,
            model=response.model,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )

    def list_models(self) -> list[ModelInfo]:
        try:
            # Solo los activos: los retirados ya no responden. La página se recorre entera.
            page = self._client.models.list(lifecycle=["active"], limit=100)
            return [ModelInfo(id=model.id, name=model.display_name) for model in page]
        except (anthropic.RateLimitError, anthropic.APIConnectionError) as error:
            raise LLMUnavailable(type(error).__name__) from None
        except anthropic.APIStatusError as error:
            if error.status_code >= 500:
                raise LLMUnavailable(f"HTTP {error.status_code}") from None
            raise LLMError(f"HTTP {error.status_code}: {error.message}") from None
