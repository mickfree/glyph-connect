"""Perfil de modelos: qué proveedor y qué modelo usa cada cliente en cada tarea del flujo.

Spec: openspec/changes/chat-pipeline/specs/llm/spec.md
"""

import os

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models

from core import secrets
from core.llm import TASKS

ANTHROPIC = "anthropic"
GEMINI = "gemini"

# Modelos recomendados de cada proveedor: uno económico para lo sencillo, uno más capaz para
# escribir el SQL y el más capaz solo para corregirlo. Se usan en las tareas que el perfil deja
# vacías.
RECOMMENDED_MODELS = {
    ANTHROPIC: {
        "rewrite": "claude-haiku-5-5",
        "select_tables": "claude-sonnet-5-5",
        "generate_sql": "claude-sonnet-5-5",
        "fix_sql": "claude-opus-5-5",
        "answer": "claude-haiku-5-5",
    },
    GEMINI: {
        "rewrite": "gemini-3.5-flash-lite",
        "select_tables": "gemini-3.8-flash",
        "generate_sql": "gemini-3.8-flash",
        "fix_sql": "gemini-4-carbon",
        "answer": "gemini-3.5-flash-lite",
    },
}
# Con qué empieza el nombre de los modelos de cada proveedor, para avisar de una mezcla.
MODEL_PREFIX = {ANTHROPIC: "claude-", GEMINI: "gemini-"}
# Variable de entorno de la clave cuando no se guarda una en el perfil.
KEY_VARIABLES = {ANTHROPIC: "ANTHROPIC_API_KEY", GEMINI: "GEMINI_API_KEY"}

DEFAULT_PROVIDER = ANTHROPIC
DEFAULT_MODELS = RECOMMENDED_MODELS[DEFAULT_PROVIDER]

TASK_LABELS = {
    "rewrite": "reescribir la pregunta",
    "select_tables": "elegir tablas",
    "generate_sql": "generar el SQL",
    "fix_sql": "corregir el SQL",
    "answer": "redactar la respuesta",
}


def _model_field(task: str) -> models.CharField:
    return models.CharField(
        f"modelo para {TASK_LABELS[task]}",
        max_length=80,
        blank=True,
        help_text="Vacío: el recomendado del proveedor.",
    )


class ModelProfile(models.Model):
    """Sin cliente, es el perfil por defecto: lo usan los clientes que no tienen uno propio."""

    class Provider(models.TextChoices):
        ANTHROPIC = ANTHROPIC, "Anthropic (Claude)"
        GEMINI = GEMINI, "Google (Gemini)"

    client = models.OneToOneField(
        "clients.Client",
        on_delete=models.CASCADE,
        related_name="model_profile",
        verbose_name="cliente",
        null=True,
        blank=True,
        help_text="Vacío: perfil por defecto, para los clientes sin perfil propio.",
    )
    provider = models.CharField(
        "proveedor", max_length=20, choices=Provider.choices, default=DEFAULT_PROVIDER
    )
    # Clave escrita desde el panel, cifrada con la llave de GLYPH_SECRETS_KEY. Nunca en claro.
    api_key_encrypted = models.TextField("clave de API cifrada", blank=True, editable=False)
    api_key_env_var = models.CharField(
        "variable de entorno de la clave de API",
        max_length=128,
        blank=True,
        validators=[RegexValidator(r"^[A-Z][A-Z0-9_]*$", "Usa mayúsculas, números y guion bajo.")],
        help_text="Solo si la clave no se guarda aquí. Vacío: la variable habitual del "
        "proveedor (ANTHROPIC_API_KEY o GEMINI_API_KEY).",
    )
    rewrite_model = _model_field("rewrite")
    select_tables_model = _model_field("select_tables")
    generate_sql_model = _model_field("generate_sql")
    fix_sql_model = _model_field("fix_sql")
    answer_model = _model_field("answer")
    rows_can_leave = models.BooleanField(
        "las filas pueden enviarse al proveedor",
        default=False,
        help_text="Marcado: un modelo redacta la respuesta leyendo las filas. Desmarcado: la "
        "respuesta es una tabla con una frase fija y ninguna fila sale de Glyph. La pregunta y "
        "los nombres de las tablas y columnas permitidas se envían siempre.",
    )
    updated_at = models.DateTimeField("modificado", auto_now=True)

    class Meta:
        verbose_name = "perfil de modelos"
        verbose_name_plural = "perfiles de modelos"
        ordering = ["client__name"]

    def __str__(self) -> str:
        return f"Perfil de {self.client}" if self.client_id else "Perfil por defecto"

    @property
    def models_by_task(self) -> dict[str, str]:
        recommended = RECOMMENDED_MODELS[self.provider]
        return {task: getattr(self, f"{task}_model") or recommended[task] for task in TASKS}

    @property
    def models_labeled(self) -> list[tuple[str, str]]:
        """Para mostrar: (para qué se usa, modelo)."""
        return [(TASK_LABELS[task], model) for task, model in self.models_by_task.items()]

    @property
    def key_variable(self) -> str:
        return self.api_key_env_var or KEY_VARIABLES[self.provider]

    @property
    def has_stored_key(self) -> bool:
        return bool(self.api_key_encrypted)

    @property
    def key_status(self) -> str:
        """Dónde está la clave, sin mostrarla: stored, env o missing."""
        if self.api_key_encrypted:
            return "stored"
        return "env" if os.environ.get(self.key_variable) else "missing"

    def api_key(self) -> str:
        """La clave en claro, solo en memoria. Lanza `SecretsError` si no se puede descifrar."""
        if self.api_key_encrypted:
            return secrets.decrypt(self.api_key_encrypted, settings.GLYPH_SECRETS_KEYS)
        return os.environ.get(self.key_variable, "")
