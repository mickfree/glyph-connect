"""Formularios de las fuentes."""

from django import forms
from django.conf import settings

from core import secrets

from .models import DataSource


class DataSourceForm(forms.ModelForm):
    """Alta y edición de una fuente desde el panel.

    La clave se escribe aquí y se guarda cifrada. La alternativa de dejarla en una variable de
    entorno no se ofrece en el panel: queda en el admin, para quien no quiera guardar nada.
    """

    # Solo escritura: nunca se rellena con la clave guardada (render_value=False).
    password = forms.CharField(
        label="clave",
        required=False,
        strip=False,
        max_length=512,
        widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "new-password"}),
    )

    class Meta:
        model = DataSource
        fields = [
            "name", "engine", "host", "port", "database", "username", "password",
            "timeout_seconds", "max_rows", "max_connections", "is_active",
        ]  # fmt: skip

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        password = self.fields["password"]
        if self.instance.has_stored_password:
            password.help_text = (
                "Hay una clave guardada, cifrada. Déjalo vacío para conservarla o escribe otra "
                "para reemplazarla."
            )
        elif self.instance.password_env_var:
            password.help_text = (
                f"Hoy la clave se lee de la variable de entorno {self.instance.password_env_var}. "
                "Déjalo vacío para seguir así, o escribe la clave para guardarla cifrada."
            )
        else:
            password.help_text = "Se guarda cifrada y no se vuelve a mostrar."

    def clean(self):
        cleaned = super().clean()
        password = cleaned.get("password")
        if password:
            # Se cifra aquí para avisar en el formulario si falta la llave. El valor cifrado se
            # asigna a la fuente solo al guardar.
            try:
                self._encrypted = secrets.encrypt(password, settings.GLYPH_SECRETS_KEYS)
            except secrets.SecretsError as error:
                self.add_error("password", f"No se puede guardar la clave: {error}")
        elif not (self.instance.has_stored_password or self.instance.password_env_var):
            self.add_error("password", "Escribe la clave de la fuente.")
        return cleaned

    def save(self, commit=True):
        source = super().save(commit=False)
        if self.cleaned_data.get("password"):
            # Una fuente usa la clave guardada o la variable, no las dos.
            source.password_encrypted = self._encrypted
            source.password_env_var = ""
        if commit:
            source.save()
        return source
