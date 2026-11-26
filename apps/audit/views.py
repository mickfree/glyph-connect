"""Auditoría: solo consulta. Aquí no se crea, edita ni borra nada."""

from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render

from apps.panel.access import panel_view

from .filters import ExchangeFailureFilter, QuestionFilter
from .models import QuestionLog, TokenExchangeFailure


@panel_view("audit.view_questionlog")
def question_list(request):
    questions = QuestionLog.objects.all()
    filter = QuestionFilter(request.GET, queryset=questions)

    page = Paginator(filter.qs, 30).get_page(request.GET.get("page"))
    context = {"page": page, "filter": filter, "section": "audit"}
    if request.htmx:
        return render(request, "panel/audit/_questions.html", context)
    return render(request, "panel/audit/questions.html", context)


@panel_view("audit.view_questionlog")
def question_detail(request, pk):
    question = get_object_or_404(QuestionLog, pk=pk)
    context = {
        "question": question,
        "queries": question.queries.order_by("position"),
        "usages": question.usages.all(),
        "section": "audit",
    }
    return render(request, "panel/audit/question.html", context)


@panel_view("audit.view_tokenexchangefailure")
def exchange_list(request):
    failures = TokenExchangeFailure.objects.all()
    filter = ExchangeFailureFilter(request.GET, queryset=failures)

    page = Paginator(filter.qs, 30).get_page(request.GET.get("page"))
    context = {"page": page, "filter": filter, "section": "exchanges"}
    if request.htmx:
        return render(request, "panel/audit/_exchanges.html", context)
    return render(request, "panel/audit/exchanges.html", context)
