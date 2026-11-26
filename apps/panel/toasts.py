"""Avisos flotantes (toasts) del panel.

Las vistas avisan con `django.contrib.messages`, como siempre. Cómo llega el aviso al navegador
depende de la respuesta:

- Página entera: la plantilla base pinta los mensajes pendientes en el contenedor de avisos.
- Fragmento de htmx: este middleware los saca de la cola y los manda en la cabecera `HX-Trigger`
  como el evento `toast`, que escucha static/panel/toasts.js. Así una acción que solo cambia un
  trozo de la página también avisa.
- Redirección (también la de htmx, `HX-Redirect`): no se tocan; los pinta la página siguiente.
"""

import json

from django.contrib import messages

LEVELS = {
    messages.DEBUG: "info",
    messages.INFO: "info",
    messages.SUCCESS: "ok",
    messages.WARNING: "warn",
    messages.ERROR: "bad",
}


def toast_level(message) -> str:
    """Tono del aviso en la interfaz: ok, info, warn o bad."""
    return LEVELS.get(message.level, "info")


class HtmxToastMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if not getattr(request, "htmx", False):
            return response
        if 300 <= response.status_code < 400 or response.has_header("HX-Redirect"):
            return response

        # Leer la cola la vacía: estos mensajes ya no salen en la página siguiente.
        toasts = [{"level": toast_level(m), "text": str(m)} for m in messages.get_messages(request)]
        if not toasts:
            return response

        triggers = {}
        if response.has_header("HX-Trigger"):
            current = response["HX-Trigger"]
            try:
                triggers = json.loads(current)
            except ValueError:
                # Forma corta: nombres de eventos separados por coma, sin datos.
                triggers = {name.strip(): None for name in current.split(",") if name.strip()}
        triggers["toast"] = toasts
        response["HX-Trigger"] = json.dumps(triggers)
        return response
