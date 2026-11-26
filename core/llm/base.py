"""Interfaz propia para llamar modelos. El flujo solo conoce lo que hay en este archivo.

Ningún SDK de proveedor se importa aquí ni en `core/pipeline.py`: cada proveedor vive en su
módulo y cumple `Provider`. No depende de Django.

Spec: openspec/changes/chat-pipeline/specs/llm/spec.md
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

# Tareas del flujo. Cada una tiene su modelo en el perfil del cliente.
REWRITE = "rewrite"
SELECT_TABLES = "select_tables"
GENERATE_SQL = "generate_sql"
FIX_SQL = "fix_sql"
ANSWER = "answer"
TASKS = (REWRITE, SELECT_TABLES, GENERATE_SQL, FIX_SQL, ANSWER)

DEFAULT_TIMEOUT_SECONDS = 60
DEFAULT_RETRIES = 2


@dataclass(frozen=True)
class Message:
    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True)
class LLMRequest:
    task: str
    model: str
    system: str
    messages: tuple[Message, ...]
    # Esquema JSON de la salida esperada. Sin esquema, la salida es texto libre.
    schema: Mapping[str, Any] | None = None
    max_tokens: int = 8000
    # Profundidad de razonamiento, para los proveedores que la admiten: low, medium, high.
    effort: str | None = None


@dataclass(frozen=True)
class LLMResponse:
    text: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    # La salida ya convertida y comprobada contra el esquema, si la petición tenía uno.
    data: dict[str, Any] | None = None


@dataclass(frozen=True)
class Usage:
    """Consumo de una llamada, para atribuir el costo a cada cliente."""

    task: str
    provider: str
    model: str
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class ModelInfo:
    """Un modelo que el proveedor ofrece con la clave usada. `name` es para mostrar."""

    id: str
    name: str


class Provider(Protocol):
    name: str

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Hace una llamada. Lanza `LLMError` o una de sus subclases; nunca un error del SDK."""
        ...

    def list_models(self) -> list[ModelInfo]:
        """Modelos de texto disponibles con esta clave, en el orden del proveedor.

        Lanza `LLMError` (clave incorrecta) o `LLMUnavailable` (red, saturación).
        """
        ...


@dataclass(frozen=True)
class ModelProfile:
    """Qué proveedor y qué modelo usa un cliente en cada tarea."""

    provider: Provider
    models: Mapping[str, str]
    # Si las filas devueltas por las fuentes pueden enviarse al proveedor.
    rows_can_leave: bool = False
    retries: int = DEFAULT_RETRIES
    usages: list[Usage] = field(default_factory=list, compare=False)

    def model_for(self, task: str) -> str:
        return self.models[task]


# --- Errores ------------------------------------------------------------------------------


class LLMError(Exception):
    """Base de los errores de modelos. Su texto es para registros, nunca para el usuario."""


class LLMUnavailable(LLMError):
    """Fallo transitorio del proveedor: saturación, límite de uso, corte de red, tiempo agotado."""


class LLMMissingKey(LLMError):
    """Falta la variable de entorno con la clave del proveedor."""

    def __init__(self, provider: str, variable: str) -> None:
        super().__init__(
            f"Falta la variable de entorno {variable} con la clave del proveedor '{provider}'."
        )
        self.variable = variable


class LLMRefused(LLMError):
    """El proveedor se negó a responder."""


class LLMBadOutput(LLMError):
    """La salida no tiene la forma pedida. Cuenta como un fallo del paso."""


# --- Llamada ------------------------------------------------------------------------------


def call(
    profile: ModelProfile,
    request: LLMRequest,
    *,
    sleep: Callable[[float], None] = time.sleep,
) -> LLMResponse:
    """Llama al proveedor del perfil, reintenta los fallos transitorios y comprueba la salida.

    Anota el consumo en `profile.usages`. Una salida que no cumple el esquema no se reintenta
    aquí: quien conduce el flujo decide si eso cuenta como un intento.
    """
    attempt = 0
    while True:
        try:
            response = profile.provider.complete(request)
            break
        except LLMUnavailable:
            if attempt >= profile.retries:
                raise
            attempt += 1
            sleep(min(2.0**attempt, 8.0))

    profile.usages.append(
        Usage(
            task=request.task,
            provider=profile.provider.name,
            model=response.model or request.model,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
        )
    )
    if request.schema is None:
        return response
    return LLMResponse(
        text=response.text,
        model=response.model,
        input_tokens=response.input_tokens,
        output_tokens=response.output_tokens,
        data=parse_structured(response.text, request.schema),
    )


def parse_structured(text: str, schema: Mapping[str, Any]) -> dict[str, Any]:
    """Convierte la salida a datos y la comprueba contra el esquema."""
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        raise LLMBadOutput("La salida no es JSON.") from None
    problem = _mismatch(data, schema, "salida")
    if problem:
        raise LLMBadOutput(problem)
    return data


_TYPES: dict[str, type | tuple[type, ...]] = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "integer": int,
    "number": (int, float),
}


def _mismatch(value: Any, schema: Mapping[str, Any], path: str) -> str | None:
    """Primera diferencia entre el valor y el esquema, o None. Cubre lo que usa el flujo."""
    expected = schema.get("type")
    if expected:
        python_type = _TYPES[expected]
        # `bool` es subclase de `int`: un booleano no vale como número.
        wrong_bool = isinstance(value, bool) and expected in ("integer", "number")
        if not isinstance(value, python_type) or wrong_bool:
            return f"{path}: se esperaba {expected}."
    if "enum" in schema and value not in schema["enum"]:
        return f"{path}: valor fuera de las opciones."
    if expected == "object":
        for key in schema.get("required", []):
            if key not in value:
                return f"{path}: falta '{key}'."
        for key, subschema in schema.get("properties", {}).items():
            if key in value:
                problem = _mismatch(value[key], subschema, f"{path}.{key}")
                if problem:
                    return problem
    if expected == "array" and "items" in schema:
        for index, item in enumerate(value):
            problem = _mismatch(item, schema["items"], f"{path}[{index}]")
            if problem:
                return problem
    return None
