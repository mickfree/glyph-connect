"""Piezas comunes de los filtros de los listados (django-filter).

Cada app define sus filtros en su `filters.py`. La vista arma su consulta, se la pasa al
filtro con `request.GET` y pagina `filtro.qs`; el formulario lo dibuja `<c-filters>`.
"""

import django_filters as filters
from django import forms


def search_filter(placeholder: str, method: str = "search") -> filters.CharFilter:
    """Caja de búsqueda `q`. El método del filtro decide en qué campos busca."""
    widget = forms.TextInput(attrs={"type": "search", "placeholder": placeholder})
    return filters.CharFilter(method=method, label=placeholder, widget=widget)


def date_filter(label: str, lookup: str) -> filters.DateFilter:
    return filters.DateFilter(
        field_name="created_at",
        lookup_expr=lookup,
        label=label,
        widget=forms.DateInput(attrs={"type": "date"}),
    )
