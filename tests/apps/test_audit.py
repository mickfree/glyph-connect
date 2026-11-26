"""Pruebas de la spec `audit`. Cada prueba nombra el escenario que cubre."""

from dataclasses import replace
from datetime import timedelta
from io import StringIO

import pytest
from django.core.management import call_command
from django.db.models import Sum
from django.utils import timezone

from apps.audit.models import (
    AppendOnlyError,
    ModelUsage,
    QueryLog,
    QuestionLog,
    TokenExchangeFailure,
)
from apps.audit.recorder import record_no_permission, record_question, record_usage
from core.access import SourceAccess
from core.execution import run_query
from core.identity import Identity
from core.sql_validation import AllowedSchema
from tests.core.test_execution import (  # noqa: F401  (fixtures de la base de pruebas)
    mysql_source,
    postgres_source,
    source,
    source_password,
)

pytestmark = pytest.mark.django_db

OPERADOR = Identity(client="centro-control", user="42", role="Operador")
QUESTION = "¿cómo se llaman los conductores?"


def ask(source, *answers: str, identity: Identity = OPERADOR, question: str = QUESTION):  # noqa: F811
    """Corre el flujo real (validar y ejecutar) con consultas fijas y lo registra."""
    access = SourceAccess(
        source=source.name,
        dialect=source.dialect,
        max_rows=source.max_rows,
        timeout_seconds=source.timeout_seconds,
        allowed=AllowedSchema.of({"conductor": ["id", "nombre", "edad"]}),
    )
    pending = list(answers)
    outcome = run_query(lambda _: pending.pop(0), access, source)
    return record_question(identity, question, source.name, outcome, duration_ms=12)


def stored_text(log: QuestionLog) -> str:
    """Todo lo que quedó guardado de una pregunta, como texto."""
    rows = [vars(log), *(vars(query) for query in log.queries.all())]
    return " ".join(str(row) for row in rows)


# --- Requirement: Registro de cada pregunta ------------------------------------------------


def test_scenario_answered_question(source):  # noqa: F811
    log = ask(source, "select nombre from conductor order by id")

    assert (log.client, log.user, log.role) == ("centro-control", "42", "Operador")
    assert log.question == QUESTION
    assert log.source == source.name
    assert log.outcome == QuestionLog.Outcome.ANSWERED
    assert log.created_at is not None and log.duration_ms == 12
    query = log.queries.get()
    assert query.status == QueryLog.Status.EXECUTED
    assert query.generated_sql == "select nombre from conductor order by id"
    assert query.final_sql != query.generated_sql and "LIMIT 200" in query.final_sql
    assert query.row_count == 3
    assert query.duration_ms is not None


def test_scenario_question_with_retry(source):  # noqa: F811
    # `edad` está permitida pero no existe en la base: la primera consulta falla allí.
    log = ask(source, "SELECT edad FROM conductor", "SELECT nombre FROM conductor")

    first, second = log.queries.order_by("position")
    assert (first.position, first.status) == (1, QueryLog.Status.FAILED)
    assert "edad" in first.reason and first.row_count is None
    assert (second.position, second.status) == (2, QueryLog.Status.EXECUTED)
    assert second.row_count == 3
    assert log.outcome == QuestionLog.Outcome.ANSWERED


# --- Requirement: Registro de lo denegado --------------------------------------------------


def test_scenario_rejected_query(source):  # noqa: F811
    rejected_sql = "SELECT telefono FROM conductor"
    log = ask(source, rejected_sql, rejected_sql)

    assert log.outcome == QuestionLog.Outcome.REJECTED
    assert "telefono" in log.detail
    query = log.queries.first()
    assert query.status == QueryLog.Status.REJECTED
    assert query.generated_sql == rejected_sql
    assert query.rule == "column_not_allowed"
    assert query.reason and query.final_sql == ""


def test_question_without_enough_permission():
    log = record_no_permission(OPERADOR, "¿cuánto gana cada empleado?")

    assert log.outcome == QuestionLog.Outcome.NO_PERMISSION
    assert log.detail and not log.queries.exists()


def test_question_that_fails_on_a_down_source(source):  # noqa: F811
    log = ask(replace(source, port=1), "SELECT nombre FROM conductor")

    assert log.outcome == QuestionLog.Outcome.FAILED
    assert log.queries.get().status == QueryLog.Status.FAILED


# --- Requirement: No se guardan los datos devueltos ----------------------------------------


def test_scenario_query_with_personal_data(source):  # noqa: F811
    log = ask(source, "SELECT nombre FROM conductor ORDER BY id")

    text = stored_text(log)
    assert "SELECT" in text and log.queries.get().row_count == 3
    for name in ("Ana", "Luis", "Rosa"):
        assert name not in text


# --- Requirement: Registro de solo adición -------------------------------------------------


def test_records_cannot_be_modified_or_deleted(source):  # noqa: F811
    log = ask(source, "SELECT nombre FROM conductor")

    log.outcome = QuestionLog.Outcome.REJECTED
    with pytest.raises(AppendOnlyError):
        log.save()
    with pytest.raises(AppendOnlyError):
        log.delete()
    with pytest.raises(AppendOnlyError):
        log.queries.get().delete()
    assert QuestionLog.objects.get(pk=log.pk).outcome == QuestionLog.Outcome.ANSWERED


AUDIT_ADMIN = ["audit/questionlog", "audit/tokenexchangefailure"]


@pytest.mark.parametrize("model", AUDIT_ADMIN)
def test_scenario_admin_offers_no_edit_or_delete(admin_client, source, model):  # noqa: F811
    log = ask(source, "SELECT nombre FROM conductor")
    failure = TokenExchangeFailure.objects.create(reason="invalid_credential")
    pk = log.pk if model.endswith("questionlog") else failure.pk

    listing = admin_client.get(f"/admin/{model}/")
    detail = admin_client.get(f"/admin/{model}/{pk}/change/")

    assert listing.status_code == 200 and detail.status_code == 200
    assert "delete_selected" not in listing.content.decode()
    assert 'name="_save"' not in detail.content.decode()
    assert admin_client.get(f"/admin/{model}/add/").status_code == 403
    assert admin_client.post(f"/admin/{model}/{pk}/delete/", {"post": "yes"}).status_code == 403
    assert admin_client.post(f"/admin/{model}/{pk}/change/", {"user": "otro"}).status_code == 403


def test_retention_is_the_only_way_to_delete(source):  # noqa: F811
    old = ask(source, "SELECT nombre FROM conductor", question="vieja")
    recent = ask(source, "SELECT nombre FROM conductor", question="reciente")
    QuestionLog.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=400))
    out = StringIO()

    call_command("purge_audit", "--older-than-days", "365", "--dry-run", stdout=out)
    assert "1 preguntas" in out.getvalue() and QuestionLog.objects.count() == 2

    call_command("purge_audit", "--older-than-days", "365", stdout=out)
    assert list(QuestionLog.objects.all()) == [recent]
    assert QueryLog.objects.count() == 1


# --- Requirement: Consumo de modelos -------------------------------------------------------


def test_scenario_cost_per_client(source):  # noqa: F811
    portal = Identity(client="portal", user="7", role="Cliente")
    first = ask(source, "SELECT nombre FROM conductor")
    second = ask(source, "SELECT nombre FROM conductor")
    other = ask(source, "SELECT nombre FROM conductor", identity=portal)
    record_usage(first, "generate_sql", "modelo-a", input_tokens=1000, output_tokens=100)
    record_usage(first, "answer", "modelo-b", input_tokens=300, output_tokens=50)
    record_usage(second, "generate_sql", "modelo-a", input_tokens=900, output_tokens=80)
    record_usage(other, "generate_sql", "modelo-a", input_tokens=10, output_tokens=5)

    totals = {
        row["question__client"]: (row["tokens_in"], row["tokens_out"])
        for row in ModelUsage.objects.values("question__client").annotate(
            tokens_in=Sum("input_tokens"), tokens_out=Sum("output_tokens")
        )
    }

    assert totals == {"centro-control": (2200, 230), "portal": (10, 5)}


# --- Requirement: Consulta de la auditoría -------------------------------------------------


def test_scenario_rejections_of_one_user(admin_client, source):  # noqa: F811
    other_user = replace(OPERADOR, user="77")
    rejected = "SELECT telefono FROM conductor"
    ask(source, rejected, rejected, question="rechazada del 42")
    ask(source, "SELECT nombre FROM conductor", question="respondida del 42")
    ask(source, rejected, rejected, identity=other_user, question="rechazada del 77")

    response = admin_client.get("/admin/audit/questionlog/?q=42&outcome__exact=rejected")

    html = response.content.decode()
    assert "rechazada del 42" in html
    assert "respondida del 42" not in html
    assert "rechazada del 77" not in html


@pytest.mark.parametrize(
    "query", ["client=centro-control", "role=Operador", "source=pg-test", "created_at__year=2026"]
)
def test_audit_filters_are_available(admin_client, query):
    assert admin_client.get(f"/admin/audit/questionlog/?{query}").status_code == 200
