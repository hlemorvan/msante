"""Exercises all three branches of /internal/llm/invoke (Anthropic, the
local OpenAI-compatible fallback, and the STUB) by monkeypatching the
module-level client singletons directly -- no real API key or network
endpoint is needed for any of the three paths.
"""

from fastapi.testclient import TestClient

from app import llm_proxy
from app.main import app

client = TestClient(app)

HEADERS = {"X-Internal-Key": llm_proxy.INTERNAL_SHARED_SECRET}
BODY = {"system": "Tu es concis.", "messages": [{"role": "user", "content": "Bonjour"}]}


def test_rejects_calls_without_the_internal_shared_secret():
    resp = client.post("/internal/llm/invoke", json=BODY)
    assert resp.status_code in (401, 422)


def test_rejects_calls_with_the_wrong_internal_shared_secret():
    resp = client.post("/internal/llm/invoke", json=BODY, headers={"X-Internal-Key": "wrong"})
    assert resp.status_code == 403


def test_stub_path_when_no_provider_is_configured(monkeypatch):
    monkeypatch.setattr(llm_proxy, "_anthropic_client", None)
    monkeypatch.setattr(llm_proxy, "_openai_compatible_client", None)

    resp = client.post("/internal/llm/invoke", json=BODY, headers=HEADERS)

    assert resp.status_code == 200
    body = resp.json()
    assert body["model"] == "stub"
    assert body["content"].startswith("STUB")
    assert "Bonjour" in body["content"]


class _FakeTextBlock:
    type = "text"

    def __init__(self, text: str):
        self.text = text


class _FakeAnthropicResponse:
    def __init__(self, text: str):
        self.content = [_FakeTextBlock(text)]


class _FakeAnthropicMessages:
    def create(self, **kwargs):
        return _FakeAnthropicResponse("reponse anthropic simulee")


class _FakeAnthropicClient:
    messages = _FakeAnthropicMessages()


def test_anthropic_path_when_a_real_client_is_configured(monkeypatch):
    monkeypatch.setattr(llm_proxy, "_anthropic_client", _FakeAnthropicClient())

    resp = client.post("/internal/llm/invoke", json=BODY, headers=HEADERS)

    assert resp.status_code == 200
    body = resp.json()
    assert body["content"] == "reponse anthropic simulee"
    assert body["model"] == llm_proxy.ANTHROPIC_MODEL


class _FakeChoice:
    def __init__(self, content: str):
        self.message = type("Msg", (), {"content": content})()


class _FakeOpenAIResponse:
    def __init__(self, content: str):
        self.choices = [_FakeChoice(content)]


class _FakeOpenAICompletions:
    def create(self, **kwargs):
        return _FakeOpenAIResponse("reponse vllm simulee  ")


class _FakeOpenAIChat:
    completions = _FakeOpenAICompletions()


class _FakeOpenAIClient:
    chat = _FakeOpenAIChat()


def test_openai_compatible_fallback_path_when_configured(monkeypatch):
    monkeypatch.setattr(llm_proxy, "_anthropic_client", None)
    monkeypatch.setattr(llm_proxy, "_openai_compatible_client", _FakeOpenAIClient())

    resp = client.post("/internal/llm/invoke", json=BODY, headers=HEADERS)

    assert resp.status_code == 200
    body = resp.json()
    assert body["content"] == "reponse vllm simulee"  # stripped
    assert body["model"] == llm_proxy.LLM_MODEL
