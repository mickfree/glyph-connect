"""Respuesta del chat en streaming (Server-Sent Events).

Eventos, en orden:

- `conversation`: `{"id"}`, la conversación a la que pertenece el mensaje (nueva o la enviada).
- `progress`: `{"stage"}`, en qué anda, en palabras para el usuario. Nunca el SQL, nombres de
  tablas ni detalles internos.
- `answer`: `{"text"}`, el texto de la respuesta.
- `done`: `{"outcome", "columns", "rows", "truncated", "question_id", "conversation_id"}`. Las
  filas solo vienen si hubo respuesta con datos, con las columnas que el rol puede ver.
- `error`: `{"message"}`, un mensaje genérico si algo se rompió a mitad. Cierra el flujo.

El flujo corre en un hilo aparte que solo habla con los modelos y con la fuente. La auditoría y
la conversación se guardan en el hilo de la petición, también si el cliente cerró la conexión
antes de terminar.

Spec: openspec/changes/chat-pipeline/specs/chat-api/spec.md
"""

import json
import logging
import queue
import threading
import time

from django.core.serializers.json import DjangoJSONEncoder
from django.http import StreamingHttpResponse
from django.utils import timezone

from apps.audit.models import QuestionLog
from apps.audit.recorder import record_pipeline
from apps.conversations.models import Conversation
from apps.llm.profiles import profile_for
from apps.sources.contexts import source_contexts
from core import pipeline
from core.identity import Identity

logger = logging.getLogger(__name__)

FIRST_STAGE = "Entendiendo la pregunta"
# Paso que terminó → lo que viene. Solo palabras para el usuario, sin nada interno.
NEXT_STAGE = {
    "Reescribir la pregunta": "Buscando dónde están los datos",
    "Elegir fuente y tablas": "Preparando la consulta",
    "Generar el SQL": "Consultando los datos",
    "Corregir el SQL": "Consultando los datos",
    "Validar y ejecutar": "Preparando la respuesta",
}


class _Encoder(DjangoJSONEncoder):
    """Fechas, decimales y UUID como texto; cualquier otro valor raro de la base, también."""

    def default(self, value):
        try:
            return super().default(value)
        except TypeError:
            return str(value)


def _event(name: str, data: dict) -> bytes:
    payload = json.dumps(data, cls=_Encoder, ensure_ascii=False)
    return f"event: {name}\ndata: {payload}\n\n".encode()


def chat_response(
    identity: Identity, text: str, conversation: Conversation
) -> StreamingHttpResponse:
    # Todo lo que toca la base de Glyph se lee aquí, antes de abrir el hilo.
    sources = source_contexts(identity.client, identity.role)
    profile = profile_for(identity.client)
    history = conversation.history(identity.role)
    started = time.monotonic()
    events: queue.Queue = queue.Queue()

    def work():
        try:
            result = pipeline.answer_question(
                text,
                sources=sources,
                profile=profile,
                now=timezone.localtime(),
                history=history,
                on_step=lambda step: events.put(("step", step)),
            )
        except Exception as error:  # noqa: BLE001  (answer_question no debería lanzar)
            logger.exception("El flujo de chat falló sin desenlace")
            result = pipeline.PipelineResult(
                pipeline.FAILED, pipeline.MSG_UNAVAILABLE, text, detail=f"Error interno: {error}"
            )
            events.put(("error", result))
            return
        events.put(("done", result))

    threading.Thread(target=work, daemon=True).start()
    saved: dict = {}  # "result": el desenlace ya llegó; "log": ya se guardó

    def save(result: pipeline.PipelineResult) -> QuestionLog:
        duration_ms = int((time.monotonic() - started) * 1000)
        log = record_pipeline(identity, result, duration_ms, QuestionLog.Channel.CHAT)
        conversation.add_exchange(identity.role, text, result, log)
        saved["log"] = log
        return log

    def stream():
        try:
            yield _event("conversation", {"id": str(conversation.id)})
            yield _event("progress", {"stage": FIRST_STAGE})
            last_stage = FIRST_STAGE
            while True:
                kind, value = events.get()
                if kind == "step":
                    stage = NEXT_STAGE.get(value.name)
                    if stage and stage != last_stage:
                        last_stage = stage
                        yield _event("progress", {"stage": stage})
                    continue
                saved["result"] = value
                log = save(value)
                if kind == "error":
                    yield _event("error", {"message": value.message})
                    return
                yield _event("answer", {"text": value.message})
                answered = value.outcome == pipeline.ANSWERED
                yield _event(
                    "done",
                    {
                        "outcome": value.outcome,
                        "columns": list(value.columns) if answered else [],
                        "rows": [list(row) for row in value.rows] if answered else [],
                        "truncated": value.truncated,
                        "question_id": log.pk,
                        "conversation_id": str(conversation.id),
                    },
                )
                return
        finally:
            # El cliente cerró la conexión antes del final: se espera al flujo y se registra
            # igual, para que la pregunta quede en la auditoría y en la conversación.
            if "result" not in saved:
                while True:
                    kind, value = events.get()
                    if kind != "step":
                        save(value)
                        break

    response = StreamingHttpResponse(stream(), content_type="text/event-stream")
    response["Cache-Control"] = "no-cache"
    # Que ningún proxy junte los eventos: cada uno debe llegar en cuanto se escribe.
    response["X-Accel-Buffering"] = "no"
    return response
