"""Filtro de la matriz de permisos de un rol."""

import django_filters as filters
from django import forms

from apps.sources.filters import SourceTableFilter


class RoleTableFilter(SourceTableFilter):
    """Tablas en la matriz de permisos de un rol."""

    only_granted = filters.BooleanFilter(
        method="granted", label="Solo las permitidas", widget=forms.CheckboxInput
    )

    def __init__(self, *args, role, **kwargs):
        super().__init__(*args, **kwargs)
        self.role = role

    def granted(self, queryset, name, value):
        return queryset.filter(permissions__role=self.role) if value else queryset
