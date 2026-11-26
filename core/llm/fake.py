"""Proveedor falso para pruebas: responde lo que se le programa, sin red ni clave de API."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from .base import LLMError, LLMRequest, LLMResponse, ModelInfo

Reply = str | dict[str, Any] | Exception | Callable[[LLMRequest], "Reply"]


class FakeProvider:
    """Responde por tarea. Cada tarea tiene una cola de respuestas; la última se repite.

    Una respuesta puede ser texto, un dict (se envía como JSON), una excepción (se lanza) o una
    función que recibe la petición. Guarda las peticiones recibidas en `requests`.
    """

    name = "fake"

    def __init__(
        self,
        replies: dict[str, Reply | list[Reply]] | None = None,
        models: list[str] | Exception | None = None,
    ) -> None:
        # Lo que devuelve list_models(): ids de modelos, o una excepción que se lanza.
        self._models = models if models is not None else []
        self._replies: dict[str, list[Reply]] = {
            task: list(value) if isinstance(value, list) else [value]
            for task, value in (replies or {}).items()
        }
        self.requests: list[LLMRequest] = []

    def tasks_called(self) -> list[str]:
        return [request.task for request in self.requests]

    def last(self, task: str) -> LLMRequest:
        return [request for request in self.requests if request.task == task][-1]

    def complete(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        queue = self._replies.get(request.task)
        if not queue:
            raise LLMError(f"El proveedor falso no tiene respuesta para '{request.task}'.")
        reply = queue.pop(0) if len(queue) > 1 else queue[0]
        while callable(reply) and not isinstance(reply, Exception):
            reply = reply(request)
        if isinstance(reply, Exception):
            raise reply
        text = reply if isinstance(reply, str) else json.dumps(reply)
        return LLMResponse(text=text, model=request.model, input_tokens=10, output_tokens=5)

    def list_models(self) -> list[ModelInfo]:
        if isinstance(self._models, Exception):
            raise self._models
        return [ModelInfo(id=model, name=model) for model in self._models]
