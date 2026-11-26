"""Zona de pruebas: hacerle una pregunta o una consulta a Glyph con el rol que se elija.

Usa el mismo flujo, la misma validación y la misma ejecución que el chat. La diferencia es que
muestra cada paso, que es lo que permite saber dónde falla una respuesta. Las pruebas quedan en
la auditoría con origen «zona de pruebas».

Spec: openspec/changes/chat-pipeline/specs/playground/spec.md
"""

import json
import queue
import threading
import time

from django.http import StreamingHttpResponse
from django.shortcuts import render
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.audit.models import QuestionLog
from apps.audit.recorder import record_pipeline
from apps.llm.profiles import profile_for
from apps.panel.access import panel_view
from apps.sources.contexts import source_contexts
from core import llm, pipeline
from core.execution import ExecutionError, run_query
from core.identity import Identity

from .forms import SQL, PlaygroundForm

PERMISSION = "playground.use_playground"
SESSION_KEY = "playground_conversation"
SQL_QUESTION = "(consulta SQL escrita en la zona de pruebas)"
RESULT = "panel/playground/_result.html"


@panel_view(PERMISSION)
def playground(request):
    """Sin JavaScript o en las pruebas: responde de una vez, cuando termina."""
    form = PlaygroundForm(request.POST or None)
    context = {"form": form, "section": "playground"}
    if request.method != "POST":
        return render(request, "panel/playground/index.html", context)
    if not form.is_valid():
        return render(request, "panel/playground/_result.html", context)

    run = _Prepared(request, form)
    result = run.execute()
    return render(request, "panel/playground/_result.html", run.finish(context, result))


@require_POST
@panel_view(PERMISSION)
def playground_stream(request):
    """Lo mismo, pero contando el avance: una línea JSON por cada paso terminado y, al final,
    otra con el HTML del resultado. Lo lee static/panel/playground.js.

    El flujo corre en un hilo aparte y solo habla con los modelos y con la fuente; la base de
    Glyph (auditoría, sesión) se toca aquí, en el hilo de la petición, antes y después.
    """
    form = PlaygroundForm(request.POST)
    context = {"form": form, "section": "playground"}

    def stream():
        if not form.is_valid():
            yield _line(html=render_to_string(RESULT, context, request))
            return
        run = _Prepared(request, form)
        events: queue.Queue = queue.Queue()

        def work():
            try:
                events.put(("done", run.execute(on_step=lambda step: events.put(("step", step)))))
            except Exception as error:  # noqa: BLE001  (se reenvía al hilo de la petición)
                events.put(("error", error))

        threading.Thread(target=work, daemon=True).start()
        while True:
            kind, value = events.get()
            if kind == "step":
                yield _line(step={"name": value.name, "detail": value.detail[:300]})
            elif kind == "error":
                raise value
            else:
                html = render_to_string(RESULT, run.finish(context, value), request)
                # La sesión ya se guardó al empezar la respuesta: la conversación se guarda aquí.
                if request.session.modified:
                    request.session.save()
                yield _line(html=html)
                return

    response = StreamingHttpResponse(stream(), content_type="application/x-ndjson")
    # Que ningún intermediario junte las líneas: cada una debe llegar en cuanto se escribe.
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response


def _line(**data) -> bytes:
    return (json.dumps(data, ensure_ascii=False) + "\n").encode()


class _Prepared:
    """Una prueba lista para correr: quién pregunta, qué ve y con qué modelos."""

    def __init__(self, request, form: PlaygroundForm) -> None:
        self.request = request
        self.role = form.cleaned_data["role"]
        self.text = form.cleaned_data["text"]
        self.sql_mode = form.cleaned_data["mode"] == SQL
        self.chosen_source = form.cleaned_data["source"]
        self.identity = Identity(
            client=self.role.client.slug,
            user=f"panel:{request.user.get_username()}",
            role=self.role.name,
        )
        self.started = time.monotonic()
        self.sources = source_contexts(self.identity.client, self.identity.role)
        self.history = [] if self.sql_mode else _history(request, self.role.pk)
        self.profile = None if self.sql_mode else profile_for(self.identity.client)

    def execute(self, on_step=None) -> pipeline.PipelineResult:
        """Solo modelos y fuente: puede correr en otro hilo."""
        if self.sql_mode:
            return _run_sql(self.text, self.sources, self.chosen_source)
        return pipeline.answer_question(
            self.text,
            sources=self.sources,
            profile=self.profile,
            now=timezone.localtime(),
            history=self.history,
            on_step=on_step,
        )

    def finish(self, context: dict, result: pipeline.PipelineResult) -> dict:
        """Deja constancia en la auditoría y arma lo que muestra el resultado."""
        if not self.sql_mode:
            context["history_used"] = len(self.history)
            _remember(self.request, self.role.pk, result)
        duration_ms = int((time.monotonic() - self.started) * 1000)
        log = record_pipeline(self.identity, result, duration_ms, QuestionLog.Channel.PLAYGROUND)
        context.update(
            result=result,
            log=log,
            role=self.role,
            duration_ms=duration_ms,
            attempts=result.query.attempts if result.query else (),
            input_tokens=sum(usage.input_tokens for usage in result.usages),
            output_tokens=sum(usage.output_tokens for usage in result.usages),
        )
        return context


@require_POST
@panel_view(PERMISSION)
def playground_reset(request):
    """Olvida la conversación en curso: la siguiente pregunta no tendrá contexto."""
    request.session.pop(SESSION_KEY, None)
    return render(request, "panel/playground/_result.html", {"reset": True})


def _run_sql(sql: str, sources, chosen) -> pipeline.PipelineResult:
    """Valida y ejecuta una consulta escrita a mano, con el permiso del rol. Sin modelos."""

    def stop(outcome: str, message: str) -> pipeline.PipelineResult:
        return pipeline.PipelineResult(outcome, message, SQL_QUESTION, detail=message)

    if not sources:
        return stop(pipeline.NO_PERMISSION, "El rol no tiene ninguna tabla permitida.")
    if chosen is not None:
        name = chosen.name
    elif len(sources) == 1:
        name = next(iter(sources))
    else:
        return stop(pipeline.FAILED, "El rol ve varias fuentes: elige en cuál correr la consulta.")
    if name not in sources:
        return stop(pipeline.NO_PERMISSION, f"El rol no tiene permiso sobre la fuente «{name}».")

    context = sources[name]
    try:
        query = run_query(lambda _: sql, context.access, context.connect(), max_attempts=1)
    except ExecutionError as error:
        return stop(pipeline.FAILED, str(error))
    if query.result is not None:
        outcome, message = pipeline.ANSWERED, pipeline.MSG_TABLE
    elif not query.attempts[-1].validation.accepted:
        outcome, message = pipeline.REJECTED, "La validación rechazó la consulta."
    else:
        outcome, message = pipeline.FAILED, "La base no pudo ejecutar la consulta."
    truncated = bool(query.result and query.result.row_count >= context.access.max_rows)
    return pipeline.PipelineResult(
        outcome, message, SQL_QUESTION, source=name, query=query, truncated=truncated
    )


def _history(request, role_id: int) -> list[llm.Message]:
    stored = request.session.get(SESSION_KEY) or {}
    if stored.get("role") != role_id:
        return []
    return [llm.Message(item["role"], item["content"]) for item in stored.get("messages", [])]


def _remember(request, role_id: int, result: pipeline.PipelineResult) -> None:
    """Guarda la pregunta y el texto de la respuesta para la siguiente. Las filas, nunca."""
    if result.outcome not in (pipeline.ANSWERED, pipeline.NO_QUERY):
        return
    messages = [
        {"role": message.role, "content": message.content} for message in _history(request, role_id)
    ]
    messages += [
        {"role": "user", "content": result.question},
        {"role": "assistant", "content": result.message},
    ]
    request.session[SESSION_KEY] = {
        "role": role_id,
        "messages": messages[-pipeline.HISTORY_MESSAGES :],
    }
