"""Formularios de las pantallas de cuenta (django-allauth), con los textos del panel."""

from allauth.account.forms import LoginForm


class PanelLoginForm(LoginForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Etiquetas sin dos puntos al final.
        self.label_suffix = ""
        self.fields["login"].label = "Usuario o correo"
        self.fields["login"].widget.attrs["placeholder"] = "tu.usuario"
        self.fields["password"].widget.attrs["placeholder"] = "••••••••"
        self.fields["remember"].label = "Mantener la sesión en este equipo"
