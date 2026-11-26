from django.contrib import admin

from .models import ModelProfile


@admin.register(ModelProfile)
class ModelProfileAdmin(admin.ModelAdmin):
    list_display = ["__str__", "provider", "key_status", "rows_can_leave", "updated_at"]
    readonly_fields = ["key_status"]
    fieldsets = [
        (
            None,
            {
                "fields": ["client", "provider", "api_key_env_var", "key_status"],
                "description": "La clave de API se escribe en el panel (Modelos), que la guarda "
                "cifrada, o se lee de una variable de entorno. Aquí no se puede escribir ni ver.",
            },
        ),
        (
            "Modelo de cada tarea",
            {
                "fields": [
                    "rewrite_model",
                    "select_tables_model",
                    "generate_sql_model",
                    "fix_sql_model",
                    "answer_model",
                ],  # fmt: skip
            },
        ),
        ("Salida de datos", {"fields": ["rows_can_leave"]}),
    ]

    @admin.display(description="clave de API")
    def key_status(self, obj) -> str:
        return {"stored": "Guardada, cifrada", "env": f"En {obj.key_variable}"}.get(
            obj.key_status, "Falta"
        )
