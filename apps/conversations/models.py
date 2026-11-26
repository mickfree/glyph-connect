"""Conversaciones del chat: las preguntas de un usuario y el texto de cada respuesta.

Las filas que devuelve una consulta nunca se guardan aquí, igual que en la auditoría.

Spec: openspec/changes/chat-pipeline/specs/chat-api/spec.md (Conversación)
"""

import uuid

from django.db import models

from core import llm, pipeline

# Desenlaces cuya pregunta y respuesta sirven de contexto para la siguiente pregunta. Un fallo
# o un rechazo solo traería ruido.
IN_CONTEXT = {pipeline.ANSWERED, pipeline.NO_QUERY}


class Conversation(models.Model):
    """Pertenece a un cliente y a uno de sus usuarios: nadie más la puede leer ni continuar."""

    # Un identificador que no se puede adivinar: el cliente lo recibe y lo reenvía.
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client = models.CharField("cliente", max_length=64)
    user = models.CharField("usuario", max_length=128)
    created_at = models.DateTimeField("creada", auto_now_add=True)
    updated_at = models.DateTimeField("última actividad", auto_now=True, db_index=True)

    class Meta:
        verbose_name = "conversación"
        verbose_name_plural = "conversaciones"
        ordering = ["-updated_at"]
        indexes = [models.Index(fields=["client", "user"])]

    def __str__(self) -> str:
        return f"{self.client} · {self.user} · {self.created_at:%Y-%m-%d %H:%M}"

    def history(self, role: str) -> list[llm.Message]:
        """Los últimos mensajes útiles como contexto, solo los enviados con este rol.

        Si el rol del usuario cambió, lo que respondió el rol anterior no se reenvía al modelo:
        podría contener datos que el rol actual no puede ver.
        """
        recent = self.messages.filter(role=role, in_context=True).order_by("-created_at", "-id")
        latest = list(recent[: pipeline.HISTORY_MESSAGES])
        return [llm.Message(message.author, message.content) for message in reversed(latest)]

    def add_exchange(self, role: str, question: str, result, question_log) -> None:
        """Guarda la pregunta y el texto de la respuesta. Las filas, nunca."""
        in_context = result.outcome in IN_CONTEXT
        common = {"role": role, "in_context": in_context, "question_log": question_log}
        self.messages.create(author=Message.Author.USER, content=question, **common)
        self.messages.create(author=Message.Author.ASSISTANT, content=result.message, **common)
        # Marca la actividad: la purga cuenta desde aquí.
        self.save(update_fields=["updated_at"])


class Message(models.Model):
    class Author(models.TextChoices):
        USER = "user", "usuario"
        ASSISTANT = "assistant", "Glyph"

    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="messages"
    )
    author = models.CharField("autor", max_length=10, choices=Author.choices)
    # Rol del token con el que se envió la pregunta.
    role = models.CharField("rol", max_length=80)
    content = models.TextField("texto")
    in_context = models.BooleanField(
        "sirve de contexto",
        default=True,
        help_text="Falso si la pregunta falló o fue rechazada: no se reenvía al modelo.",
    )
    # La pregunta en la auditoría, con su SQL. Sirve para revisar una respuesta reclamada.
    question_log = models.ForeignKey(
        "audit.QuestionLog",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    created_at = models.DateTimeField("enviado", auto_now_add=True)

    class Meta:
        verbose_name = "mensaje"
        verbose_name_plural = "mensajes"
        ordering = ["created_at", "id"]

    def __str__(self) -> str:
        return f"{self.get_author_display()}: {self.content[:60]}"
