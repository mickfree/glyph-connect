# Imagen de desarrollo de Glyph. En docker compose el código se monta en /app, así que los
# cambios se ven sin reconstruir; reconstruir solo hace falta al cambiar dependencias.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Primero las dependencias, para que la capa se reutilice mientras pyproject.toml no cambie.
COPY pyproject.toml ./
COPY apps/__init__.py apps/__init__.py
COPY core/__init__.py core/__init__.py
COPY api/__init__.py api/__init__.py
COPY config/__init__.py config/__init__.py
RUN pip install -e ".[dev]"

COPY . .

EXPOSE 8000
CMD ["uvicorn", "config.asgi:application", "--host", "0.0.0.0", "--port", "8000"]
