"""Configuración única de Glyph. Lo que cambia por entorno se lee de .env con prefijo GLYPH_."""

import sys
from importlib.util import find_spec
from pathlib import Path

import environ
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env")

DEBUG = env.bool("GLYPH_DEBUG", default=False)

# En desarrollo se tolera una clave fija; fuera de DEBUG la variable es obligatoria.
SECRET_KEY = env.str("GLYPH_SECRET_KEY", default="")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured(
            "Falta GLYPH_SECRET_KEY (obligatoria si GLYPH_DEBUG no es true)."
        )
    SECRET_KEY = "solo-para-desarrollo-local"  # noqa: S105

ALLOWED_HOSTS = env.list("GLYPH_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

# Apps de terceros que necesitan registrarse. Django Ninja no lo requiere.
THIRD_PARTY_APPS = [
    "allauth",
    "allauth.account",
    "django_htmx",
    "django_cotton",
    "django_filters",
]

LOCAL_APPS = [
    "apps.sources",
    "apps.clients",
    "apps.permissions",
    "apps.audit",
    "apps.llm",
    "apps.playground",
    "apps.conversations",
    "apps.panel",
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "api.cors.ApiCorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "django_htmx.middleware.HtmxMiddleware",
    "apps.panel.toasts.HtmxToastMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.panel.context.static_version",
            ],
        },
    },
]

# Base propia de Glyph (configuración y auditoría). Las fuentes de los clientes no pasan por aquí.
DATABASES = {
    "default": env.db(
        "GLYPH_DATABASE_URL",
        default="postgres://glyph:glyph@127.0.0.1:5440/glyph",
    ),
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Inicio de sesión del panel (django-allauth) ---
# Es el acceso de las personas que configuran Glyph. No tiene relación con el token de chat.
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]
LOGIN_URL = "account_login"
LOGIN_REDIRECT_URL = "/panel/"
ACCOUNT_LOGOUT_REDIRECT_URL = "account_login"
ACCOUNT_LOGIN_METHODS = {"username", "email"}
# Nadie se registra solo: las cuentas las crea un administrador desde el admin.
ACCOUNT_SIGNUP_ENABLED = False
ACCOUNT_SIGNUP_FIELDS = ["email*", "username*", "password1*", "password2*"]
ACCOUNT_EMAIL_VERIFICATION = "none"
# La sesión termina al cerrar el navegador salvo que la persona marque «recordarme».
ACCOUNT_SESSION_REMEMBER = None
ACCOUNT_FORMS = {"login": "config.account_forms.PanelLoginForm"}

# Fuera de desarrollo las cookies de sesión solo viajan por HTTPS.
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG

# Correo (restablecer contraseña). Por defecto se imprime en la consola del servidor.
MAILERS = {
    "default": {
        "BACKEND": env.str(
            "GLYPH_EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend"
        ),
    },
}
DEFAULT_FROM_EMAIL = env.str("GLYPH_DEFAULT_FROM_EMAIL", default="glyph@localhost")

# Llave que cifra las claves de las fuentes guardadas desde el panel. Varias, separadas por
# coma, para rotar: la primera cifra y todas descifran. Vacío: el panel no acepta claves y las
# fuentes solo pueden usar una variable de entorno.
GLYPH_SECRETS_KEYS = env.list("GLYPH_SECRETS_KEY", default=[])

# --- Flujo de chat ---
# Catálogo de cada fuente: catalog/<fuente>/<dominio>.yaml. Vive en el repositorio.
GLYPH_CATALOG_DIR = BASE_DIR / "catalog"
# Tiempo máximo de cada llamada a un modelo. La clave de cada proveedor se lee de la variable
# de entorno que indica el perfil de modelos (por defecto, ANTHROPIC_API_KEY).
GLYPH_LLM_TIMEOUT_SECONDS = env.int("GLYPH_LLM_TIMEOUT_SECONDS", default=60)
# Días sin actividad tras los que `purge_conversations` borra una conversación.
GLYPH_CONVERSATION_DAYS = env.int("GLYPH_CONVERSATION_DAYS", default=30)

LANGUAGE_CODE = "es"
TIME_ZONE = env.str("GLYPH_TIME_ZONE", default="America/Lima")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Token de chat ---
# Clave privada Ed25519 con la que Glyph firma los tokens. Se genera con
# `manage.py generate_token_key` y no se versiona.
TOKEN_PRIVATE_KEY_FILE = Path(
    env.str("GLYPH_TOKEN_PRIVATE_KEY_FILE", default="") or BASE_DIR / "keys" / "token_private.pem"
)
TOKEN_ISSUER = env.str("GLYPH_TOKEN_ISSUER", default="glyph")
TOKEN_TTL_SECONDS = env.int("GLYPH_TOKEN_TTL_SECONDS", default=900)

# --- Herramientas de desarrollo ---
# Barra de depuración (consultas SQL de cada página), recarga del navegador al guardar y los
# comandos de django-extensions (shell_plus, show_urls…). Solo con GLYPH_DEBUG=true, fuera de las
# pruebas y si están instaladas (vienen en el extra «dev»).
DEV_TOOLS_PACKAGES = ["debug_toolbar", "django_browser_reload", "django_extensions"]
GLYPH_DEV_TOOLS = (
    DEBUG
    and "pytest" not in sys.modules
    and all(find_spec(package) for package in DEV_TOOLS_PACKAGES)
)
if GLYPH_DEV_TOOLS:
    INSTALLED_APPS += DEV_TOOLS_PACKAGES
    # La barra va lo más arriba posible; la recarga, al final (las dos tocan el HTML de salida).
    MIDDLEWARE = [
        "debug_toolbar.middleware.DebugToolbarMiddleware",
        *MIDDLEWARE,
        "django_browser_reload.middleware.BrowserReloadMiddleware",
    ]
    INTERNAL_IPS = ["127.0.0.1", "::1"]
    DEBUG_TOOLBAR_CONFIG = {
        # Dentro de Docker la petición llega desde la puerta de enlace de la red, no 127.0.0.1.
        "SHOW_TOOLBAR_CALLBACK": "debug_toolbar.middleware.show_toolbar_with_docker",
        # Las peticiones de htmx también se registran: se ven desde el panel «History».
        "UPDATE_ON_FETCH": True,
        # Que htmx no borre la barra al cambiar trozos de la página.
        "ROOT_TAG_EXTRA_ATTRS": "hx-preserve",
    }
