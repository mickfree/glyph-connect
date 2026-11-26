"""Escritura de la auditoría. Es la única puerta: el resto del código no crea registros a mano."""

from collections.abc import Iterable

from django.db import transaction

from core.execution import Attempt, QueryOutcome
from core.identity import Identity
from core.pipeline import PipelineResult

from .models import ModelUsage, QueryLog, QuestionLog, TokenExchangeFailure

NO_PERMISSION_DETAIL = "El rol no tiene permiso sobre ninguna tabla que responda la pregunta."


@transaction.atomic
def record_pipeline(
    identity: Identity,
    result: PipelineResult,
    duration_ms: int,
    channel: str = QuestionLog.Channel.CHAT,
) -> QuestionLog:
    """Registra una pregunta que recorrió el flujo de chat, sea cual sea su desenlace.

    Guarda la pregunta original, las consultas intentadas y el consumo de cada llamada a un
    modelo. Las filas devueltas, nunca.
    """
    if result.query is not None:
        log = record_question(
            identity, result.question, result.source, result.query, duration_ms, channel
        )
    else:
        log = QuestionLog.objects.create(
            channel=channel,
            client=identity.client,
            user=identity.user,
            role=identity.role,
            question=result.question,
            source=result.source,
            outcome=result.outcome,
            detail=result.detail,
            duration_ms=duration_ms,
        )
    for usage in result.usages:
        record_usage(log, usage.task, usage.model, usage.input_tokens, usage.output_tokens)
    return log


@transaction.atomic
def record_question(
    identity: Identity,
    question: str,
    source: str,
    outcome: QueryOutcome,
    duration_ms: int,
    channel: str = QuestionLog.Channel.CHAT,
) -> QuestionLog:
    """Registra una pregunta con todas las consultas que se intentaron, en orden.

    De cada consulta se guarda el SQL y el número de filas; las filas, nunca.
    """
    log = QuestionLog.objects.create(
        channel=channel,
        client=identity.client,
        user=identity.user,
        role=identity.role,
        question=question,
        source=source,
        outcome=_question_outcome(outcome),
        detail=_last_error(outcome.attempts),
        duration_ms=duration_ms,
    )
    last = len(outcome.attempts)
    for position, attempt in enumerate(outcome.attempts, start=1):
        executed = attempt.validation.accepted and attempt.error is None
        result = outcome.result if executed and position == last else None
        QueryLog.objects.create(
            question=log,
            position=position,
            status=_query_status(attempt),
            generated_sql=attempt.sql,
            final_sql=attempt.validation.sql or "",
            rule=attempt.validation.rule or "",
            reason=attempt.error or "",
            row_count=result.row_count if result else None,
            duration_ms=result.elapsed_ms if result else None,
        )
    return log


def record_no_permission(identity: Identity, question: str, duration_ms: int = 0) -> QuestionLog:
    """Registra una pregunta que no llegó a generar SQL porque el rol no ve nada que la responda."""
    return QuestionLog.objects.create(
        client=identity.client,
        user=identity.user,
        role=identity.role,
        question=question,
        outcome=QuestionLog.Outcome.NO_PERMISSION,
        detail=NO_PERMISSION_DETAIL,
        duration_ms=duration_ms,
    )


def record_usage(
    question: QuestionLog, step: str, model: str, input_tokens: int, output_tokens: int
) -> ModelUsage:
    return ModelUsage.objects.create(
        question=question,
        step=step,
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )


def record_failed_exchange(
    request, reason: str, *, client: str = "", user: str = "", role: str = ""
) -> TokenExchangeFailure:
    """Registra un canje rechazado: de dónde vino y por qué. La credencial no se recibe aquí."""
    return TokenExchangeFailure.objects.create(
        reason=reason,
        client=client,
        user=user[:128],
        role=role[:128],
        remote_addr=request.META.get("REMOTE_ADDR", "")[:64],
        origin=request.headers.get("Origin", "")[:255],
    )


def _question_outcome(outcome: QueryOutcome) -> str:
    if outcome.result is not None:
        return QuestionLog.Outcome.ANSWERED
    if outcome.attempts and not outcome.attempts[-1].validation.accepted:
        return QuestionLog.Outcome.REJECTED
    return QuestionLog.Outcome.FAILED


def _query_status(attempt: Attempt) -> str:
    if not attempt.validation.accepted:
        return QueryLog.Status.REJECTED
    return QueryLog.Status.FAILED if attempt.error else QueryLog.Status.EXECUTED


def _last_error(attempts: Iterable[Attempt]) -> str:
    errors = [attempt.error for attempt in attempts if attempt.error]
    return errors[-1] if errors else ""
