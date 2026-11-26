from django import forms
from django.contrib import admin

from apps.sources.models import SourceColumn

from .models import Role, TablePermission


class TablePermissionInline(admin.TabularInline):
    model = TablePermission
    fields = ["table", "all_columns"]
    autocomplete_fields = ["table"]
    extra = 1
    show_change_link = True
    verbose_name_plural = (
        "permisos de tabla (las columnas se marcan abriendo cada permiso con «Modificar»)"
    )


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ["name", "client", "table_count"]
    list_filter = ["client"]
    search_fields = ["name", "client__name"]
    inlines = [TablePermissionInline]

    @admin.display(description="tablas permitidas")
    def table_count(self, obj) -> int:
        return obj.table_permissions.count()


class TablePermissionForm(forms.ModelForm):
    class Meta:
        model = TablePermission
        fields = ["role", "table", "all_columns", "columns"]

    def clean(self):
        cleaned = super().clean()
        table = cleaned.get("table")
        foreign = [c.name for c in cleaned.get("columns", []) if table and c.table_id != table.id]
        if foreign:
            raise forms.ValidationError(
                f"Estas columnas no pertenecen a la tabla elegida: {', '.join(foreign)}."
            )
        return cleaned


@admin.register(TablePermission)
class TablePermissionAdmin(admin.ModelAdmin):
    form = TablePermissionForm
    list_display = ["role", "table", "columns_summary"]
    list_filter = ["role__client", "role", "table__source"]
    search_fields = ["table__name", "role__name"]
    autocomplete_fields = ["table"]
    filter_horizontal = ["columns"]

    def get_form(self, request, obj=None, **kwargs):
        # Guarda el permiso que se está editando para limitar las columnas a las de su tabla.
        request._table_permission = obj
        return super().get_form(request, obj, **kwargs)

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == "columns":
            permission = getattr(request, "_table_permission", None)
            if permission is not None:
                kwargs["queryset"] = SourceColumn.objects.filter(table=permission.table)
        return super().formfield_for_manytomany(db_field, request, **kwargs)

    @admin.display(description="columnas")
    def columns_summary(self, obj) -> str:
        if obj.all_columns:
            return "todas"
        names = [column.name for column in obj.columns.all()]
        return ", ".join(names) or "ninguna (la tabla no es visible)"
