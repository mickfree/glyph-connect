"""Cabeceras CORS de la API, según los orígenes registrados por cliente.

Esto solo decide qué páginas puede leer la respuesta desde un navegador. No es un control de
acceso: toda ruta exige además su credencial o su token, y `ChatTokenAuth` comprueba que el
origen pertenezca al cliente del token.
"""

from django.http import HttpResponse

from apps.clients.models import Client


def _registered_origins() -> set[str]:
    origins: set[str] = set()
    for client in Client.objects.filter(is_active=True).only("allowed_origins"):
        origins.update(client.origin_list)
    return origins


class ApiCorsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        origin = request.headers.get("Origin")
        if not origin or not request.path.startswith("/api/"):
            return self.get_response(request)

        allowed = origin in _registered_origins()
        is_preflight = (
            request.method == "OPTIONS" and "Access-Control-Request-Method" in request.headers
        )
        # La consulta previa del navegador llega sin token; se responde aquí.
        response = HttpResponse(status=204) if is_preflight else self.get_response(request)

        response["Vary"] = "Origin"
        if allowed:
            response["Access-Control-Allow-Origin"] = origin
            response["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
            response["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            response["Access-Control-Max-Age"] = "600"
        return response
