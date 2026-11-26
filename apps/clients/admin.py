from django.contrib import admin, messages

from apps.permissions.models import Role

from .models import Client


class RoleInline(admin.TabularInline):
    model = Role
    extra = 1
    show_change_link = True


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ["name", "slug", "source_names", "credential_status", "is_active"]
    list_filter = ["is_active"]
    search_fields = ["name", "slug"]
    prepopulated_fields = {"slug": ["name"]}
    filter_horizontal = ["sources"]
    readonly_fields = ["credential_status"]
    inlines = [RoleInline]
    actions = ["generate_credential"]

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("sources")

    @admin.display(description="fuentes permitidas")
    def source_names(self, obj) -> str:
        return ", ".join(source.name for source in obj.sources.all()) or "ninguna"

    @admin.display(description="credencial")
    def credential_status(self, obj) -> str:
        if not obj.credential_rotated_at:
            return "sin generar"
        return f"generada el {obj.credential_rotated_at:%d/%m/%Y %H:%M}"

    @admin.action(description="Generar credencial nueva (invalida la anterior)")
    def generate_credential(self, request, queryset):
        if queryset.count() != 1:
            self.message_user(
                request, "Selecciona un solo cliente para generar su credencial.", messages.ERROR
            )
            return
        client = queryset.get()
        credential = client.rotate_credential()
        # Queda en el historial que se generó, pero no el valor.
        self.log_change(request, client, "Se generó una credencial nueva.")
        self.message_user(
            request,
            f"Credencial de {client.name}: {credential} — cópiala ahora, no se volverá a mostrar. "
            "La credencial anterior dejó de funcionar.",
            messages.WARNING,
        )
