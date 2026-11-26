"""Arranque asíncrono: `uvicorn config.asgi:application`."""

import os

from django.conf import settings
from django.contrib.staticfiles.handlers import ASGIStaticFilesHandler
from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

application = get_asgi_application()

# uvicorn no sirve los estáticos como lo hace `runserver`. En desarrollo los sirve Django;
# fuera de DEBUG los debe servir el despliegue (proxy o WhiteNoise, por decidir).
if settings.DEBUG:
    application = ASGIStaticFilesHandler(application)
