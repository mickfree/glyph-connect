"""Formulario de la zona de pruebas."""

from django import forms

from apps.permissions.models import Role
from apps.sources.models import DataSource

QUESTION = "question"
SQL = "sql"


class PlaygroundForm(forms.Form):
    role = forms.ModelChoiceField(
        label="Cliente y rol",
        queryset=Role.objects.filter(client__is_active=True).select_related("client"),
        empty_label=None,
        help_text="Se responde con los permisos de este rol, igual que en el chat.",
    )
    mode = forms.ChoiceField(
        label="Qué probar",
        choices=[(QUESTION, "Una pregunta (usa modelos)"), (SQL, "Una consulta SQL (sin modelos)")],
        initial=QUESTION,
    )
    source = forms.ModelChoiceField(
        label="Fuente (solo para SQL)",
        queryset=DataSource.objects.filter(is_active=True),
        required=False,
        empty_label="La única del rol",
        to_field_name="name",
    )
    text = forms.CharField(
        label="Pregunta o consulta",
        max_length=4000,
        strip=True,
        help_text="Enter para enviar · Shift+Enter para un salto de línea.",
        widget=forms.Textarea(
            attrs={"rows": 4, "placeholder": "¿Cuántos viajes están en ruta ahora?"}
        ),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Un <select> obligatorio lee su primera opción para decidir el atributo `required`, y
        # cada lectura de las opciones de un ModelChoiceField es una consulta nueva: se leen una
        # vez y se guardan. Validar sigue usando el queryset. Con iter(): list() a secas pediría
        # antes el tamaño, que es otra consulta (COUNT).
        role = self.fields["role"]
        role.choices = list(iter(role.choices))
