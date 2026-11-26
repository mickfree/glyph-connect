from django.contrib import admin
from django.db.models import Count

from .models import DataSource, SourceColumn, SourceTable


@admin.register(DataSource)
class DataSourceAdmin(admin.ModelAdmin):
    list_display = [
        "name",
        "engine",
        "host",
        "database",
        "max_rows",
        "timeout_seconds",
        "is_active",
    ]
    list_filter = ["engine", "is_active"]
    search_fields = ["name", "host", "database"]
    readonly_fields = ["has_stored_password"]
    fieldsets = [
        (None, {"fields": ["name", "engine", "is_active"]}),
        (
            "Conexión",
            {
                "fields": [
                    "host",
                    "port",
                    "database",
                    "username",
                    "password_env_var",
                    "has_stored_password",
                ],  # fmt: skip
                "description": "La clave se escribe en el panel, que la guarda cifrada, o se "
                "lee de la variable de entorno indicada. Aquí no se puede escribir ni ver.",
            },
        ),
        ("Límites", {"fields": ["timeout_seconds", "max_rows", "max_connections"]}),
    ]


class SourceColumnInline(admin.TabularInline):
    model = SourceColumn
    extra = 3


@admin.register(SourceTable)
class SourceTableAdmin(admin.ModelAdmin):
    list_display = ["name", "source", "column_count"]
    list_filter = ["source"]
    search_fields = ["name"]
    inlines = [SourceColumnInline]

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_columns=Count("columns"))

    @admin.display(description="columnas", ordering="_columns")
    def column_count(self, obj) -> int:
        return obj._columns
