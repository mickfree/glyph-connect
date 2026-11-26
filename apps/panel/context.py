"""Datos que todas las plantillas del panel reciben."""

from django.conf import settings


def static_version(request) -> dict[str, int]:
    """Versión de los estilos y del script del panel, para añadirla a su dirección.

    El navegador guarda esos archivos; sin esto, tras un cambio sigue usando la copia vieja
    hasta que alguien fuerza la recarga. La versión es la fecha del archivo más reciente.
    """
    files = (settings.BASE_DIR / "static" / "panel").glob("*")
    return {"static_version": max((int(file.stat().st_mtime) for file in files), default=0)}
