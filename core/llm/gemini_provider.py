"""Proveedor Gemini (Google) detrás de la interfaz de `core.llm`.

Es el único módulo que importa el SDK de Google. Los reintentos los hace `core.llm.call`.
"""

from __future__ import annotations

from google import genai
from google.genai import errors, types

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

# Motivos de fin que significan que el modelo no entregó la respuesta por una política.
_REFUSALS = {"SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "MODEL_ARMOR"}


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, *, timeout: float = DEFAULT_TIMEOUT_SECONDS) -> None:
        # El SDK mide el tiempo máximo en milisegundos.
        self._client = genai.Client(
            api_key=api_key, http_options=types.HttpOptions(timeout=int(timeout * 1000))
        )

    def complete(self, request: LLMRequest) -> LLMResponse:
        config = types.GenerateContentConfig(
            system_instruction=request.system,
            max_output_tokens=request.max_tokens,
        )
        if request.schema is not None:
            config.response_mime_type = "application/json"
            config.response_json_schema = dict(request.schema)
        contents = [
            types.Content(
                role="model" if message.role == "assistant" else "user",
                parts=[types.Part(text=message.content)],
            )
            for message in request.messages
        ]

        try:
            response = self._client.models.generate_content(
                model=request.model, contents=contents, config=config
            )
        except errors.APIError as error:
            code = error.code or 0
            if code >= 500 or code in (408, 429):
                raise LLMUnavailable(f"HTTP {code}: {error.message}") from None
            # 400, 401, 403, 404: clave, modelo o petición incorrectos. No se reintenta.
            raise LLMError(f"HTTP {code}: {error.message}") from None
        except Exception as error:  # noqa: BLE001  (corte de red o tiempo agotado)
            raise LLMUnavailable(type(error).__name__) from None

        feedback = response.prompt_feedback
        if feedback is not None and feedback.block_reason:
            raise LLMRefused("El proveedor bloqueó la petición.")
        candidate = response.candidates[0] if response.candidates else None
        reason = getattr(candidate.finish_reason, "name", "") if candidate else ""
        if reason in _REFUSALS:
            raise LLMRefused(f"El modelo no respondió ({reason}).")
        if reason == "MAX_TOKENS":
            raise LLMBadOutput("La respuesta se cortó por el máximo de tokens.")

        usage = response.usage_metadata
        return LLMResponse(
            text=response.text or "",
            model=response.model_version or request.model,
            input_tokens=(usage.prompt_token_count or 0) if usage else 0,
            # Lo que el modelo razona antes de responder también se cobra como salida.
            output_tokens=(
                (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)
                if usage
                else 0
            ),
        )

    def list_models(self) -> list[ModelInfo]:
        try:
            found = []
            for model in self._client.models.list():
                # Solo los que generan texto: fuera los de embeddings y similares.
                if "generateContent" not in (model.supported_actions or []):
                    continue
                model_id = (model.name or "").removeprefix("models/")
                found.append(ModelInfo(id=model_id, name=model.display_name or model_id))
            return found
        except errors.APIError as error:
            code = error.code or 0
            if code >= 500 or code in (408, 429):
                raise LLMUnavailable(f"HTTP {code}: {error.message}") from None
            raise LLMError(f"HTTP {code}: {error.message}") from None
        except Exception as error:  # noqa: BLE001  (corte de red o tiempo agotado)
            raise LLMUnavailable(type(error).__name__) from None
