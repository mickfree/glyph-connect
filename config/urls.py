from allauth.account.decorators import secure_admin_login
from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from api.routes import api

# El admin no tiene pantalla de ingreso propia: usa la de allauth, con sus límites de intentos.
admin.site.login = secure_admin_login(admin.site.login)

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="panel:dashboard"), name="home"),
    path("accounts/", include("allauth.urls")),
    path("panel/", include("apps.panel.urls")),
    path("admin/", admin.site.urls),
    path("api/", api.urls),
]

if settings.GLYPH_DEV_TOOLS:
    from debug_toolbar.toolbar import debug_toolbar_urls

    urlpatterns += [
        path("__reload__/", include("django_browser_reload.urls")),
        *debug_toolbar_urls(),
    ]
