"""Auditoría en el admin: se consulta y se filtra, pero no se crea, edita ni borra."""

from django.contrib import admin

from .models import ModelUsage, QueryLog, QuestionLog, TokenExchangeFailure


class ReadOnlyMixin:
    def has_add_permission(self, request, obj=None) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


class QueryLogInline(ReadOnlyMixin, admin.StackedInline):
    model = QueryLog
    extra = 0
    fields = [
        "position", "status", "generated_sql", "final_sql", "rule", "reason",
        "row_count", "duration_ms",
    ]  # fmt: skip


class ModelUsageInline(ReadOnlyMixin, admin.TabularInline):
    model = ModelUsage
    extra = 0
    fields = ["step", "model", "input_tokens", "output_tokens"]


@admin.register(QuestionLog)
class QuestionLogAdmin(ReadOnlyMixin, admin.ModelAdmin):
    list_display = [
        "created_at", "client", "user", "role", "source", "outcome", "short_question",
        "duration_ms",
    ]  # fmt: skip
    list_filter = ["outcome", "client", "role", "source", "created_at"]
    # El usuario se filtra por búsqueda exacta: la lista de usuarios puede ser enorme.
    search_fields = ["=user"]
    search_help_text = "Busca por el identificador exacto del usuario."
    date_hierarchy = "created_at"
    inlines = [QueryLogInline, ModelUsageInline]

    @admin.display(description="pregunta")
    def short_question(self, obj) -> str:
        return obj.question if len(obj.question) <= 80 else obj.question[:77] + "..."


@admin.register(TokenExchangeFailure)
class TokenExchangeFailureAdmin(ReadOnlyMixin, admin.ModelAdmin):
    list_display = ["created_at", "reason", "client", "user", "role", "remote_addr", "origin"]
    list_filter = ["reason", "client", "created_at"]
    search_fields = ["=user", "remote_addr"]
    date_hierarchy = "created_at"
