"""Pruebas de la pantalla «Modelos» del panel y de los proveedores (spec `llm`)."""

from types import SimpleNamespace

import pytest
from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission

from apps.clients.models import Client
from apps.llm import profiles
from apps.llm.models import RECOMMENDED_MODELS, ModelProfile
from core import llm, secrets
from core.llm.anthropic_provider import AnthropicProvider
from core.llm.gemini_provider import GeminiProvider

pytestmark = pytest.mark.django_db

HTMX = {"HX-Request": "true"}
API_KEY = "AIza-clave-Sup3rSecreta"
GEMINI = {"client": "", "provider": "gemini", "api_key": API_KEY}


@pytest.fixture(autouse=True)
def environment(settings, monkeypatch):
    settings.GLYPH_SECRETS_KEYS = [secrets.generate_key()]
    for variable in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(variable, raising=False)


@pytest.fixture
def centro(db):
    return Client.objects.create(name="Centro de Control", slug="centro-control")


def create(admin_client, **data):
    return admin_client.post("/panel/models/new/", {**GEMINI, **data}, headers=HTMX)


# --- Requirement: Modelo por cliente y por tarea, configurable desde el panel -------------


def test_list_explains_the_factory_profile_when_there_is_none(admin_client):
    html = admin_client.get("/panel/models/").content.decode()

    assert "No hay perfil por defecto" in html and "ANTHROPIC_API_KEY" in html


def test_scenario_create_default_profile_with_gemini(admin_client):
    response = create(admin_client)

    profile = ModelProfile.objects.get()
    assert response["HX-Redirect"] == "/panel/models/"
    assert profile.client is None and profile.provider == "gemini"
    # Las tareas que se dejan vacías usan los modelos recomendados del proveedor.
    assert profile.models_by_task == RECOMMENDED_MODELS["gemini"]
    assert isinstance(profiles.profile_for("cualquiera").provider, GeminiProvider)


def test_scenario_api_key_is_stored_encrypted_and_never_shown(admin_client):
    response = create(admin_client)

    profile = ModelProfile.objects.get()
    listing = admin_client.get("/panel/models/").content.decode()
    form = admin_client.get(f"/panel/models/{profile.pk}/edit/").content.decode()
    admin = admin_client.get(f"/admin/llm/modelprofile/{profile.pk}/change/").content.decode()

    assert profile.api_key_encrypted and API_KEY not in profile.api_key_encrypted
    assert profile.api_key() == API_KEY
    for html in (response.content.decode(), listing, form, admin):
        assert API_KEY not in html and profile.api_key_encrypted not in html
    assert "Guardada, cifrada" in listing and "Hay una clave guardada" in form
    assert not LogEntry.objects.filter(change_message__contains=API_KEY).exists()


def test_edit_without_typing_the_key_keeps_it(admin_client):
    create(admin_client)
    profile = ModelProfile.objects.get()

    admin_client.post(
        f"/panel/models/{profile.pk}/edit/",
        {**GEMINI, "api_key": "", "rows_can_leave": "on"},
        headers=HTMX,
    )

    profile.refresh_from_db()
    assert profile.rows_can_leave is True and profile.api_key() == API_KEY


def test_scenario_changing_provider_asks_for_the_new_key(admin_client):
    create(admin_client)
    profile = ModelProfile.objects.get()

    response = admin_client.post(
        f"/panel/models/{profile.pk}/edit/",
        {**GEMINI, "provider": "anthropic", "api_key": ""},
        headers=HTMX,
    )

    profile.refresh_from_db()
    assert "escribe la clave de API del nuevo proveedor" in response.content.decode()
    assert profile.provider == "gemini"


def test_scenario_model_of_another_provider_is_rejected(admin_client):
    response = create(admin_client, generate_sql_model="claude-sonnet-5-5")

    assert "No parece un modelo de este proveedor" in response.content.decode()
    assert not ModelProfile.objects.exists()


def test_custom_model_for_one_task(admin_client):
    create(admin_client, fix_sql_model="gemini-4-hydrogen")

    models = ModelProfile.objects.get().models_by_task
    assert models["fix_sql"] == "gemini-4-hydrogen"
    assert models["rewrite"] == RECOMMENDED_MODELS["gemini"]["rewrite"]


def test_only_one_default_profile(admin_client):
    create(admin_client)

    response = create(admin_client)

    assert "Ya existe un perfil por defecto" in response.content.decode()
    assert ModelProfile.objects.count() == 1


def test_scenario_two_clients_two_providers(admin_client, centro):
    create(admin_client)
    create(admin_client, client=centro.pk, provider="anthropic", api_key="sk-ant-otra")

    assert isinstance(profiles.profile_for("centro-control").provider, AnthropicProvider)
    assert isinstance(profiles.profile_for("otro-cliente").provider, GeminiProvider)


def test_delete_profile(admin_client, centro):
    create(admin_client, client=centro.pk)
    profile = ModelProfile.objects.get()

    assert admin_client.get(f"/panel/models/{profile.pk}/delete/").status_code == 405
    admin_client.post(f"/panel/models/{profile.pk}/delete/", headers=HTMX)

    assert not ModelProfile.objects.exists() and Client.objects.filter(pk=centro.pk).exists()


def test_scenario_without_encryption_key_the_api_key_is_not_saved(admin_client, settings):
    settings.GLYPH_SECRETS_KEYS = []

    response = create(admin_client)

    assert "GLYPH_SECRETS_KEY" in response.content.decode()
    assert not ModelProfile.objects.exists()


def test_scenario_staff_without_permission(client):
    user = get_user_model().objects.create_user("lector", password="x", is_staff=True)
    user.user_permissions.add(Permission.objects.get(codename="view_modelprofile"))
    client.force_login(user)

    assert client.get("/panel/models/").status_code == 200
    assert client.post("/panel/models/new/", GEMINI).status_code == 403
    assert not ModelProfile.objects.exists()


# --- Requirement: Claves de proveedor ------------------------------------------------------


def test_scenario_missing_key_fails_naming_where_to_put_it():
    ModelProfile.objects.create(provider="gemini")

    provider = profiles.profile_for("x").provider
    with pytest.raises(llm.LLMError) as raised:
        provider.complete(None)

    assert "GEMINI_API_KEY" in str(raised.value) and "Modelos" in str(raised.value)


def test_key_from_the_environment_when_none_is_stored(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "clave-del-entorno")
    profile = ModelProfile.objects.create(provider="gemini")

    assert profile.key_status == "env"
    assert isinstance(profiles.profile_for("x").provider, GeminiProvider)


def test_scenario_stored_key_with_another_encryption_key(admin_client, settings):
    create(admin_client)
    settings.GLYPH_SECRETS_KEYS = [secrets.generate_key()]

    provider = profiles.profile_for("x").provider
    with pytest.raises(llm.LLMError) as raised:
        provider.complete(None)

    assert "GLYPH_SECRETS_KEY" in str(raised.value) and API_KEY not in str(raised.value)


# --- Proveedor Gemini: forma de la petición, sin llamar a la red ---------------------------

SCHEMA = {
    "type": "object",
    "properties": {"sql": {"type": "string"}},
    "required": ["sql"],
    "additionalProperties": False,
}
REQUEST = llm.LLMRequest(
    task=llm.GENERATE_SQL,
    model="gemini-3.8-flash",
    system="sistema",
    messages=(llm.Message("user", "hola"),),
    schema=SCHEMA,
)


def gemini_reply(finish="STOP", text='{"sql": "SELECT 1"}', block=None):
    return SimpleNamespace(
        text=text,
        model_version="gemini-3.8-flash",
        prompt_feedback=SimpleNamespace(block_reason=block) if block else None,
        candidates=[SimpleNamespace(finish_reason=SimpleNamespace(name=finish))],
        usage_metadata=SimpleNamespace(
            prompt_token_count=200, candidates_token_count=20, thoughts_token_count=30
        ),
    )


def gemini(monkeypatch, reply):
    provider = GeminiProvider("clave-de-prueba")
    calls = []

    def generate_content(**params):
        calls.append(params)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(provider._client.models, "generate_content", generate_content)
    return provider, calls


def test_gemini_request_shape(monkeypatch):
    provider, calls = gemini(monkeypatch, gemini_reply())

    response = provider.complete(REQUEST)

    sent = calls[0]
    assert sent["model"] == "gemini-3.8-flash"
    assert sent["config"].system_instruction == "sistema"
    assert sent["config"].response_mime_type == "application/json"
    assert sent["config"].response_json_schema == SCHEMA
    assert sent["contents"][0].role == "user" and sent["contents"][0].parts[0].text == "hola"
    assert response.text == '{"sql": "SELECT 1"}'
    # Lo que el modelo razona se cuenta como salida.
    assert (response.input_tokens, response.output_tokens) == (200, 50)


def test_gemini_works_through_the_shared_interface(monkeypatch):
    provider, _ = gemini(monkeypatch, gemini_reply())
    profile = llm.ModelProfile(provider, dict.fromkeys(llm.TASKS, "gemini-3.8-flash"))

    response = llm.call(profile, REQUEST)

    assert response.data == {"sql": "SELECT 1"} and profile.usages[0].provider == "gemini"


@pytest.mark.parametrize(
    "reply, error",
    [
        (gemini_reply(finish="SAFETY", text=""), llm.LLMRefused),
        (gemini_reply(block="PROHIBITED_CONTENT", text=""), llm.LLMRefused),
        (gemini_reply(finish="MAX_TOKENS", text='{"sql": "SEL'), llm.LLMBadOutput),
        (TimeoutError("tiempo agotado"), llm.LLMUnavailable),
    ],
)
def test_gemini_failures_become_interface_errors(monkeypatch, reply, error):
    provider, _ = gemini(monkeypatch, reply)

    with pytest.raises(error):
        provider.complete(REQUEST)


@pytest.mark.parametrize(
    "code, error", [(429, llm.LLMUnavailable), (503, llm.LLMUnavailable), (400, llm.LLMError)]
)
def test_gemini_http_errors(monkeypatch, code, error):
    from google.genai import errors

    provider, _ = gemini(monkeypatch, errors.APIError(code, {"error": {"message": "x"}}))

    with pytest.raises(error) as raised:
        provider.complete(REQUEST)

    assert type(raised.value) is error


# --- Lista de modelos del proveedor ---------------------------------------------------------

AVAILABLE_URL = "/panel/models/available/"


def test_fields_become_a_list_of_the_provider_models(admin_client, offer_models):
    keys = offer_models("gemini-3.8-flash", "gemini-4-carbon")

    html = admin_client.post(AVAILABLE_URL, GEMINI, headers=HTMX).content.decode()

    assert "2 modelos disponibles con esta clave" in html
    assert '<select name="fix_sql_model"' in html and 'value="gemini-4-carbon"' in html
    assert "Recomendado (gemini-4-carbon)" in html
    # Se pidió con la clave escrita, que no vuelve a la página.
    assert keys == [API_KEY] and API_KEY not in html


def test_without_a_key_the_fields_stay_as_text(admin_client, offer_models):
    offer_models("gemini-3.8-flash")

    html = admin_client.post(
        AVAILABLE_URL, {**GEMINI, "api_key": ""}, headers=HTMX
    ).content.decode()

    assert "Escribe la clave de API" in html and '<select name="fix_sql_model"' not in html


def test_when_the_list_fails_the_fields_stay_as_text(admin_client):
    html = admin_client.post(AVAILABLE_URL, GEMINI, headers=HTMX).content.decode()

    assert "No se pudo leer la lista de modelos" in html
    assert 'type="text" name="fix_sql_model"' in html


def test_edit_reads_the_list_with_the_stored_key(admin_client, offer_models):
    create(admin_client)
    profile = ModelProfile.objects.get()
    keys = offer_models("gemini-3.8-flash")

    admin_client.post(
        f"/panel/models/{profile.pk}/available/", {**GEMINI, "api_key": ""}, headers=HTMX
    )

    assert keys == [API_KEY]


def test_a_model_the_key_cannot_use_is_rejected(admin_client, offer_models):
    offer_models("gemini-3.8-flash")

    response = create(admin_client, fix_sql_model="gemini-3.8-flahs")

    html = response.content.decode()
    assert "no está disponible con esta clave" in html
    # El valor escrito se conserva en la lista para que se vea qué falló.
    assert "gemini-3.8-flahs (no disponible con esta clave)" in html
    assert not ModelProfile.objects.exists()


def test_a_listed_model_is_saved(admin_client, offer_models):
    offer_models("gemini-3.8-flash", "gemini-4-carbon")

    create(admin_client, fix_sql_model="gemini-4-carbon")

    assert ModelProfile.objects.get().models_by_task["fix_sql"] == "gemini-4-carbon"


def test_the_list_is_cached_between_loading_and_saving(admin_client, offer_models):
    keys = offer_models("gemini-4-carbon")

    admin_client.post(AVAILABLE_URL, GEMINI, headers=HTMX)
    create(admin_client, fix_sql_model="gemini-4-carbon")

    assert len(keys) == 1


def test_anthropic_lists_only_active_models(monkeypatch):
    provider = AnthropicProvider("clave-de-prueba")
    calls = []

    def fake_list(**params):
        calls.append(params)
        return [SimpleNamespace(id="claude-opus-5-5", display_name="Claude Opus 5.5")]

    monkeypatch.setattr(provider._client.models, "list", fake_list)

    models = provider.list_models()

    assert models == [llm.ModelInfo("claude-opus-5-5", "Claude Opus 5.5")]
    assert calls[0]["lifecycle"] == ["active"]


def test_gemini_lists_only_text_models(monkeypatch):
    provider = GeminiProvider("clave-de-prueba")
    found = [
        SimpleNamespace(
            name="models/gemini-4-carbon", display_name="Gemini 4 Carbon",
            supported_actions=["generateContent", "countTokens"],
        ),
        SimpleNamespace(
            name="models/text-embedding-9", display_name="Embedding",
            supported_actions=["embedContent"],
        ),
    ]  # fmt: skip
    monkeypatch.setattr(provider._client.models, "list", lambda: found)

    assert provider.list_models() == [llm.ModelInfo("gemini-4-carbon", "Gemini 4 Carbon")]


def test_gemini_list_errors_become_interface_errors(monkeypatch):
    from google.genai import errors

    provider = GeminiProvider("clave-de-prueba")

    def fail():
        raise errors.APIError(400, {"error": {"message": "API key not valid"}})

    monkeypatch.setattr(provider._client.models, "list", fail)

    with pytest.raises(llm.LLMError):
        provider.list_models()
