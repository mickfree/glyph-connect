"""Las pantallas del admin cargan: listado y alta de cada modelo de configuración."""

import pytest

pytestmark = pytest.mark.django_db

MODELS = [
    "sources/datasource",
    "sources/sourcetable",
    "clients/client",
    "permissions/role",
    "permissions/tablepermission",
]

# La auditoría no tiene alta: solo listado.
READ_ONLY_MODELS = [
    "audit/questionlog",
    "audit/tokenexchangefailure",
]


@pytest.mark.parametrize("model", MODELS)
@pytest.mark.parametrize("page", ["", "add/"])
def test_admin_page_renders(admin_client, model, page):
    response = admin_client.get(f"/admin/{model}/{page}")

    assert response.status_code == 200


def test_admin_requires_login(client):
    response = client.get("/admin/clients/client/")

    assert response.status_code == 302
    assert "/admin/login/" in response["Location"]


def test_password_is_never_a_field_of_a_source(admin_client):
    response = admin_client.get("/admin/sources/datasource/add/")
    html = response.content.decode()

    assert 'name="password_env_var"' not in html
    assert 'name="password"' not in html


@pytest.mark.parametrize("model", READ_ONLY_MODELS)
def test_read_only_admin_page_renders(admin_client, model):
    assert admin_client.get(f"/admin/{model}/").status_code == 200
