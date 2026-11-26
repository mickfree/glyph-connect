"""Acceso al panel y utilidades comunes de sus vistas."""

from functools import wraps

from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django_htmx.http import HttpResponseClientRedirect

__all__ = ["ADDITION", "CHANGE", "DELETION", "go", "log", "panel_view", "require"]


def panel_view(*permissions: str):
    """Exige sesión, cuenta de personal activa y los permisos de Django indicados."""

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            user = request.user
            if not user.is_authenticated:
                if request.htmx:
                    # Un fragmento no puede mostrar el ingreso: se manda la página entera.
                    return HttpResponseClientRedirect(redirect_to_login("/panel/").url)
                return redirect_to_login(request.get_full_path())
            if not (user.is_active and user.is_staff):
                raise PermissionDenied
            require(request, *permissions)
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


def require(request, *permissions: str) -> None:
    """Corta con 403 si la persona no tiene alguno de los permisos."""
    if not request.user.has_perms(permissions):
        raise PermissionDenied


def go(request, url: str):
    """Redirige tras guardar, tanto si el formulario se envió con htmx como sin él."""
    return HttpResponseClientRedirect(url) if request.htmx else redirect(url)


def log(request, obj, flag: int, message: str) -> None:
    """Deja constancia de un cambio de configuración, igual que lo hace el admin."""
    LogEntry.objects.log_actions(request.user.pk, [obj], flag, message, single_object=True)
