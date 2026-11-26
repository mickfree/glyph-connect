"""Filtros de los listados de fuentes y de tablas."""

import django_filters as filters
from django.db.models import Q

from apps.panel.filters import search_filter

from .models import DataSource, SourceTable


class SourceFilter(filters.FilterSet):
    q = search_filter("Buscar por nombre, servidor o base")

    class Meta:
        model = DataSource
        fields: list[str] = []

    def search(self, queryset, name, value):
        value = value.strip()
        return queryset.filter(
            Q(name__icontains=value) | Q(host__icontains=value) | Q(database__icontains=value)
        )


class SourceTableFilter(filters.FilterSet):
    q = search_filter("Buscar tabla")

    class Meta:
        model = SourceTable
        fields: list[str] = []

    def search(self, queryset, name, value):
        return queryset.filter(name__icontains=value.strip())
