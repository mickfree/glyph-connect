"""Filtros de la auditoría."""

import django_filters as filters
from django import forms

from apps.panel.filters import date_filter

from .models import QuestionLog, TokenExchangeFailure


def recorded_values(field: str):
    """Valores que existen en la auditoría para un campo de texto, como opciones."""

    def choices() -> list[tuple[str, str]]:
        values = QuestionLog.objects.exclude(**{field: ""}).values_list(field, flat=True)
        return [(value, value) for value in values.order_by(field).distinct()]

    return choices


class QuestionFilter(filters.FilterSet):
    outcome = filters.ChoiceFilter(
        choices=QuestionLog.Outcome.choices, label="Resultado", empty_label="Todos"
    )
    channel = filters.ChoiceFilter(
        choices=QuestionLog.Channel.choices, label="Origen", empty_label="Todos"
    )
    client = filters.ChoiceFilter(
        choices=recorded_values("client"), label="Cliente", empty_label="Todos"
    )
    role = filters.ChoiceFilter(choices=recorded_values("role"), label="Rol", empty_label="Todos")
    source = filters.ChoiceFilter(
        choices=recorded_values("source"), label="Fuente", empty_label="Todas"
    )
    # Coincidencia exacta: la lista de usuarios puede ser enorme.
    user = filters.CharFilter(
        lookup_expr="exact",
        label="Usuario",
        widget=forms.TextInput(attrs={"type": "search", "placeholder": "Identificador exacto"}),
    )
    date_from = date_filter("Desde", "date__gte")
    date_to = date_filter("Hasta", "date__lte")

    class Meta:
        model = QuestionLog
        fields: list[str] = []


class ExchangeFailureFilter(filters.FilterSet):
    reason = filters.ChoiceFilter(
        choices=TokenExchangeFailure.Reason.choices, label="Motivo", empty_label="Todos"
    )
    date_from = date_filter("Desde", "date__gte")
    date_to = date_filter("Hasta", "date__lte")

    class Meta:
        model = TokenExchangeFailure
        fields: list[str] = []
