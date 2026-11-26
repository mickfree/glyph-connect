"""Auditoría: qué se preguntó, qué SQL se intentó y qué se denegó. Solo se añade.

Guarda nombres (cliente, rol, fuente) como texto y no como relación: el registro debe seguir
legible aunque después se renombre o se borre la configuración. No guarda filas de las fuentes.

Spec: openspec/changes/core-access-foundation/specs/audit/spec.md
"""

from django.db import models


class AppendOnlyError(Exception):
    """Se intentó modificar o borrar un registro de auditoría."""


class AppendOnlyModel(models.Model):
    """Un registro se crea una vez. La única baja es la purga por antigüedad (`purge_audit`)."""

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise AppendOnlyError("Los registros de auditoría no se modifican.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise AppendOnlyError("Los registros de auditoría no se borran uno a uno.")


class QuestionLog(AppendOnlyModel):
    """Un mensaje de un usuario y cómo terminó."""

    class Outcome(models.TextChoices):
        ANSWERED = "answered", "respondida"
        REJECTED = "rejected", "rechazada"
        NO_PERMISSION = "no_permission", "sin permiso"
        FAILED = "failed", "fallida"
        # Saludo, mensaje fuera de tema o pregunta que necesitó una aclaración.
        NO_QUERY = "no_query", "sin consulta"

    class Channel(models.TextChoices):
        CHAT = "chat", "chat"
        # Pruebas hechas por el personal desde el panel: no son uso real de un cliente.
        PLAYGROUND = "playground", "zona de pruebas"

    created_at = models.DateTimeField("fecha y hora", auto_now_add=True, db_index=True)
    channel = models.CharField(
        "origen", max_length=20, choices=Channel.choices, default=Channel.CHAT, db_index=True
    )
    client = models.CharField("cliente", max_length=64, db_index=True)
    user = models.CharField("usuario", max_length=128, db_index=True)
    role = models.CharField("rol", max_length=128)
    question = models.TextField("pregunta")
    source = models.CharField("fuente", max_length=64, blank=True)
    outcome = models.CharField("resultado", max_length=20, choices=Outcome.choices)
    detail = models.TextField("motivo", blank=True)
    duration_ms = models.PositiveIntegerField("duración (ms)", default=0)

    class Meta:
        verbose_name = "pregunta"
        verbose_name_plural = "preguntas"
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"{self.client}/{self.user}: {self.question[:60]}"


class QueryLog(AppendOnlyModel):
    """Cada consulta intentada para responder una pregunta, en orden."""

    class Status(models.TextChoices):
        EXECUTED = "executed", "ejecutada"
        REJECTED = "rejected", "rechazada por la validación"
        FAILED = "failed", "falló en la base"

    question = models.ForeignKey(
        QuestionLog, on_delete=models.CASCADE, related_name="queries", verbose_name="pregunta"
    )
    position = models.PositiveSmallIntegerField("intento")
    status = models.CharField("estado", max_length=20, choices=Status.choices)
    generated_sql = models.TextField("SQL generado")
    final_sql = models.TextField("SQL final", blank=True)
    rule = models.CharField("regla de rechazo", max_length=40, blank=True)
    reason = models.TextField("motivo", blank=True)
    row_count = models.PositiveIntegerField("filas devueltas", null=True, blank=True)
    duration_ms = models.PositiveIntegerField("duración (ms)", null=True, blank=True)

    class Meta:
        verbose_name = "consulta"
        verbose_name_plural = "consultas"
        ordering = ["question", "position"]
        constraints = [
            models.UniqueConstraint(fields=["question", "position"], name="unique_query_position")
        ]

    def __str__(self) -> str:
        return f"intento {self.position}: {self.get_status_display()}"


class ModelUsage(AppendOnlyModel):
    """Tokens que consumió un paso del flujo, para atribuir el costo a cada cliente."""

    question = models.ForeignKey(
        QuestionLog, on_delete=models.CASCADE, related_name="usages", verbose_name="pregunta"
    )
    step = models.CharField("paso", max_length=40)
    model = models.CharField("modelo", max_length=80)
    input_tokens = models.PositiveIntegerField("tokens de entrada", default=0)
    output_tokens = models.PositiveIntegerField("tokens de salida", default=0)

    class Meta:
        verbose_name = "consumo de modelo"
        verbose_name_plural = "consumos de modelo"
        ordering = ["question", "id"]

    def __str__(self) -> str:
        return f"{self.step}: {self.model}"


class TokenExchangeFailure(AppendOnlyModel):
    """Un canje de token rechazado. Nunca guarda la credencial que se envió."""

    class Reason(models.TextChoices):
        INVALID_CREDENTIAL = "invalid_credential", "credencial inválida o cliente inactivo"
        BROWSER_ORIGIN = "browser_origin", "pedido desde un navegador"
        ROLE_NOT_REGISTERED = "role_not_registered", "rol no registrado"

    created_at = models.DateTimeField("fecha y hora", auto_now_add=True, db_index=True)
    reason = models.CharField("motivo", max_length=30, choices=Reason.choices)
    client = models.CharField("cliente", max_length=64, blank=True)
    user = models.CharField("usuario", max_length=128, blank=True)
    role = models.CharField("rol pedido", max_length=128, blank=True)
    remote_addr = models.CharField("dirección IP", max_length=64, blank=True)
    origin = models.CharField("cabecera Origin", max_length=255, blank=True)

    class Meta:
        verbose_name = "canje fallido"
        verbose_name_plural = "canjes fallidos"
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"{self.get_reason_display()} ({self.remote_addr or 'sin IP'})"
