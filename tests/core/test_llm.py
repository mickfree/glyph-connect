"""Pruebas de la interfaz de modelos (spec `llm`). Sin red ni clave de API."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from core import llm
from core.llm.anthropic_provider import AnthropicProvider
from core.llm.fake import FakeProvider

SCHEMA = {
    "type": "object",
    "properties": {
        "sql": {"type": "string"},
        "kind": {"type": "string", "enum": ["a", "b"]},
        "tables": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["sql"],
    "additionalProperties": False,
}
MODELS = dict.fromkeys(llm.TASKS, "modelo-de-prueba")


def profile(provider, **kwargs) -> llm.ModelProfile:
    return llm.ModelProfile(provider=provider, models=MODELS, **kwargs)


def request(schema=None, task=llm.GENERATE_SQL) -> llm.LLMRequest:
    return llm.LLMRequest(
        task=task,
        model="modelo-de-prueba",
        system="sistema",
        messages=(llm.Message("user", "hola"),),
        schema=schema,
    )


# --- Requirement: Interfaz propia de modelos ----------------------------------------------


def test_scenario_tests_run_without_an_api_key():
    provider = FakeProvider({llm.GENERATE_SQL: {"sql": "SELECT 1"}})

    response = llm.call(profile(provider), request(SCHEMA))

    assert response.data == {"sql": "SELECT 1"}
    assert provider.tasks_called() == [llm.GENERATE_SQL]


def test_pipeline_code_does_not_import_a_provider_sdk():
    import core.catalog
    import core.llm.base
    import core.pipeline

    for module in (core.pipeline, core.catalog, core.llm.base):
        source = Path(module.__file__).read_text(encoding="utf-8")
        assert "import anthropic" not in source and "from anthropic" not in source


# --- Requirement: Salida estructurada verificada ------------------------------------------


@pytest.mark.parametrize(
    "reply",
    [
        "Aquí va una explicación en vez de una consulta.",
        {"otra": "cosa"},
        {"sql": 5},
        {"sql": "SELECT 1", "kind": "c"},
        {"sql": "SELECT 1", "tables": ["a", 2]},
        ["SELECT 1"],
    ],
)
def test_scenario_model_returns_something_else(reply):
    text = reply if isinstance(reply, str) else json.dumps(reply)
    provider = FakeProvider({llm.GENERATE_SQL: lambda _: text})

    with pytest.raises(llm.LLMBadOutput):
        llm.call(profile(provider), request(SCHEMA))


def test_free_text_is_returned_as_is():
    provider = FakeProvider({llm.ANSWER: "Hay 3 conductores."})

    response = llm.call(profile(provider), request(task=llm.ANSWER))

    assert response.text == "Hay 3 conductores." and response.data is None


# --- Requirement: Fallos del proveedor -----------------------------------------------------


def test_transient_failure_is_retried_a_bounded_number_of_times():
    provider = FakeProvider(
        {llm.GENERATE_SQL: [llm.LLMUnavailable("429"), llm.LLMUnavailable("503"), "listo"]}
    )
    waits = []

    response = llm.call(profile(provider, retries=2), request(), sleep=waits.append)

    assert response.text == "listo" and len(provider.requests) == 3 and len(waits) == 2


def test_scenario_provider_down():
    provider = FakeProvider({llm.GENERATE_SQL: llm.LLMUnavailable("timeout")})

    with pytest.raises(llm.LLMUnavailable):
        llm.call(profile(provider, retries=2), request(), sleep=lambda _: None)

    assert len(provider.requests) == 3


def test_configuration_error_is_not_retried():
    provider = FakeProvider({llm.GENERATE_SQL: llm.LLMError("HTTP 401")})

    with pytest.raises(llm.LLMError):
        llm.call(profile(provider, retries=2), request(), sleep=lambda _: None)

    assert len(provider.requests) == 1


# --- Requirement: Registro de consumo ------------------------------------------------------


def test_scenario_usage_of_each_call_is_recorded():
    provider = FakeProvider({llm.REWRITE: "a", llm.ANSWER: "b"})
    current = profile(provider)

    llm.call(current, request(task=llm.REWRITE))
    llm.call(current, request(task=llm.ANSWER))

    assert [(u.task, u.provider, u.model) for u in current.usages] == [
        (llm.REWRITE, "fake", "modelo-de-prueba"),
        (llm.ANSWER, "fake", "modelo-de-prueba"),
    ]
    assert all(u.input_tokens == 10 and u.output_tokens == 5 for u in current.usages)


# --- Proveedor Anthropic: forma de la petición, sin llamar a la red ------------------------


def anthropic_reply(stop_reason="end_turn", text='{"sql": "SELECT 1"}'):
    return SimpleNamespace(
        stop_reason=stop_reason,
        model="claude-sonnet-5-5",
        content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text=text),
        ],
        usage=SimpleNamespace(input_tokens=120, output_tokens=30),
    )


@pytest.fixture
def anthropic_calls(monkeypatch):
    provider = AnthropicProvider("clave-de-prueba")
    calls = {}

    def record(name, reply):
        def create(**params):
            calls[name] = params
            return reply() if callable(reply) else reply

        return create

    monkeypatch.setattr(provider._client.messages, "create", record("plain", anthropic_reply))
    monkeypatch.setattr(provider._client.beta.messages, "create", record("beta", anthropic_reply))
    return provider, calls


def test_anthropic_request_shape(anthropic_calls):
    provider, calls = anthropic_calls
    sent = llm.LLMRequest(
        task=llm.GENERATE_SQL, model="claude-haiku-5-5", system="sistema",
        messages=(llm.Message("user", "hola"),), schema=SCHEMA, effort="medium",
    )  # fmt: skip

    response = provider.complete(sent)

    params = calls["plain"]
    assert params["model"] == "claude-haiku-5-5" and params["system"] == "sistema"
    assert params["messages"] == [{"role": "user", "content": "hola"}]
    assert params["output_config"]["effort"] == "medium"
    assert params["output_config"]["format"] == {"type": "json_schema", "schema": SCHEMA}
    # Sin parámetros que estos modelos rechazan.
    assert not {"temperature", "top_p", "thinking", "tool_choice"} & set(params)
    assert response.text == '{"sql": "SELECT 1"}'
    assert (response.input_tokens, response.output_tokens) == (120, 30)


def test_anthropic_enables_refusal_fallback_where_supported(anthropic_calls):
    provider, calls = anthropic_calls
    sent = llm.LLMRequest(
        task=llm.GENERATE_SQL, model="claude-sonnet-5-5", system="s",
        messages=(llm.Message("user", "hola"),),
    )  # fmt: skip

    provider.complete(sent)

    assert calls["beta"]["fallbacks"] == "default"
    assert calls["beta"]["betas"] == ["server-side-fallback-2026-07-01"]
    assert "plain" not in calls


@pytest.mark.parametrize(
    "stop_reason, error", [("refusal", llm.LLMRefused), ("max_tokens", llm.LLMBadOutput)]
)
def test_anthropic_stop_reasons_that_are_failures(monkeypatch, stop_reason, error):
    provider = AnthropicProvider("clave-de-prueba")
    monkeypatch.setattr(
        provider._client.messages, "create", lambda **_: anthropic_reply(stop_reason)
    )
    sent = llm.LLMRequest(
        task=llm.REWRITE, model="claude-haiku-5-5", system="s",
        messages=(llm.Message("user", "hola"),),
    )  # fmt: skip

    with pytest.raises(error):
        provider.complete(sent)
