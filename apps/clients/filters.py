"""Filtro del listado de clientes."""

import django_filters as filters
from django.db.models import Q

from apps.panel.filters import search_filter

from .models import Client


class ClientFilter(filters.FilterSet):
    q = search_filter("Buscar por nombre o identificador")

    class Meta:
        model = Client
        fields: list[str] = []

    def search(self, queryset, name, value):
        value = value.strip()
        return queryset.filter(Q(name__icontains=value) | Q(slug__icontains=value))
