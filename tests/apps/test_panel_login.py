"""Pruebas de la spec `panel-login`: ingreso de las personas que configuran Glyph."""

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache

pytestmark = pytest.mark.django_db

LOGIN = "/accounts/login/"
PASSWORD = "una-clave-Larga-2026"


@pytest.fixture(autouse=True)
def clean_rate_limits():
    """Los límites de intentos viven en la caché; cada prueba empieza de cero."""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def staff(db):
    return get_user_model().objects.create_user(
        "ana", email="ana@ejemplo.pe", password=PASSWORD, is_staff=True, is_superuser=True
    )


def sign_in(client, login: str, password: str = PASSWORD):
    return client.post(LOGIN, {"login": login, "password": password})


# --- Requirement: Ingreso con cuenta propia ------------------------------------------------


def test_scenario_login_page_renders(client):
    response = client.get(LOGIN)

    assert response.status_code == 200
    assert "Glyph" in response.content.decode()


@pytest.mark.parametrize("login", ["ana", "ana@ejemplo.pe"])
def test_scenario_login_with_username_or_email(client, staff, login):
    response = sign_in(client, login)

    assert response.status_code == 302 and response["Location"] == "/panel/"
    assert client.get("/admin/").status_code == 200


def test_scenario_wrong_password(client, staff):
    response = sign_in(client, "ana", "otra-clave")

    assert response.status_code == 200
    assert client.get("/admin/", follow=False).status_code == 302


def test_error_does_not_reveal_whether_the_account_exists(client, staff):
    known = sign_in(client, "ana", "otra-clave").context["form"].errors
    unknown = sign_in(client, "nadie", "otra-clave").context["form"].errors

    assert known and known == unknown


def test_scenario_inactive_account(client, staff):
    staff.is_active = False
    staff.save()

    sign_in(client, "ana")

    assert client.get("/admin/", follow=False).status_code == 302


def test_login_returns_to_the_requested_page(client, staff):
    response = client.post(
        f"{LOGIN}?next=/admin/clients/client/", {"login": "ana", "password": PASSWORD}
    )

    assert response["Location"] == "/admin/clients/client/"


def test_login_does_not_redirect_to_another_site(client, staff):
    response = client.post(
        f"{LOGIN}?next=https://sitio-ajeno.com/", {"login": "ana", "password": PASSWORD}
    )

    assert response["Location"] == "/panel/"


# --- Requirement: El panel exige sesión ----------------------------------------------------


@pytest.mark.parametrize("path", ["/", "/admin/", "/admin/audit/questionlog/"])
def test_scenario_anonymous_visitor_ends_at_the_login(client, path):
    response = client.get(path, follow=True)

    assert response.redirect_chain[-1][0].startswith(LOGIN)
    assert response.status_code == 200


def test_scenario_account_without_panel_access(client):
    get_user_model().objects.create_user("visita", password=PASSWORD)
    sign_in(client, "visita")

    assert client.get("/admin/login/").status_code == 403
    assert client.get("/admin/clients/client/", follow=True).status_code == 403


def test_admin_has_no_login_form_of_its_own(client, staff):
    # Enviar credenciales a la pantalla del admin no inicia sesión: solo redirige al ingreso.
    response = client.post("/admin/login/", {"username": "ana", "password": PASSWORD})

    assert response.status_code == 302 and response["Location"].startswith(LOGIN)
    assert client.get("/admin/", follow=False).status_code == 302


# --- Requirement: Sin registro público -----------------------------------------------------


def test_scenario_signup_is_closed(client):
    page = client.get("/accounts/signup/")
    client.post(
        "/accounts/signup/",
        {"email": "x@ejemplo.pe", "username": "intruso", "password1": PASSWORD,
         "password2": PASSWORD},
    )  # fmt: skip

    assert 'name="password1"' not in page.content.decode()
    assert not get_user_model().objects.filter(username="intruso").exists()


# --- Requirement: Límite de intentos -------------------------------------------------------


def test_scenario_too_many_failed_attempts(client, staff):
    for _ in range(5):
        sign_in(client, "ana", "otra-clave")

    # Con el límite alcanzado, ni la clave correcta entra.
    response = sign_in(client, "ana")

    assert response.status_code == 200
    assert client.get("/admin/", follow=False).status_code == 302


def test_failed_attempts_on_one_account_do_not_block_another(client, staff):
    get_user_model().objects.create_user("luis", password=PASSWORD, is_staff=True)
    for _ in range(5):
        sign_in(client, "ana", "otra-clave")

    assert sign_in(client, "luis").status_code == 302


# --- Requirement: Cierre de sesión y contraseña --------------------------------------------


def test_scenario_logout(client, staff):
    sign_in(client, "ana")

    assert client.get("/accounts/logout/").status_code == 200  # pide confirmar; no cierra
    assert client.get("/admin/").status_code == 200
    client.post("/accounts/logout/")

    assert client.get("/admin/", follow=False).status_code == 302


def test_scenario_password_reset_email(client, staff):
    client.post("/accounts/password/reset/", {"email": "ana@ejemplo.pe"})

    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["ana@ejemplo.pe"]
    assert "/accounts/password/reset/key/" in mail.outbox[0].body


def test_password_reset_does_not_reveal_unknown_emails(client, staff):
    known = client.post("/accounts/password/reset/", {"email": "ana@ejemplo.pe"})
    unknown = client.post("/accounts/password/reset/", {"email": "nadie@ejemplo.pe"})

    assert known.status_code == unknown.status_code == 302
    assert known["Location"] == unknown["Location"]


def test_scenario_change_password_requires_the_current_one(client, staff):
    sign_in(client, "ana")
    new = "otra-clave-Larga-2027"

    client.post(
        "/accounts/password/change/",
        {"oldpassword": "no-es-la-actual", "password1": new, "password2": new},
    )
    staff.refresh_from_db()
    assert staff.check_password(PASSWORD)

    client.post(
        "/accounts/password/change/",
        {"oldpassword": PASSWORD, "password1": new, "password2": new},
    )
    staff.refresh_from_db()
    assert staff.check_password(new)


# --- El ingreso al panel no da acceso a la API de chat -------------------------------------


def test_panel_session_is_not_a_chat_token(client, staff):
    sign_in(client, "ana")

    assert client.get("/api/me").status_code == 401


def test_login_page_does_not_invite_to_sign_up(client):
    assert "/accounts/signup/" not in client.get(LOGIN).content.decode()
