import httpx

from app.llm_client import GatewayLLM


class FakeResponse:
    def __init__(self, payload: dict):
        self._payload = payload

    def raise_for_status(self) -> None:
        pass

    def json(self) -> dict:
        return self._payload


def test_invoke_posts_to_the_internal_llm_endpoint_with_the_shared_secret(monkeypatch):
    captured = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        return FakeResponse({"content": "reponse simulee"})

    monkeypatch.setattr(httpx, "post", fake_post)

    llm = GatewayLLM(gateway_url="http://fake-gateway:8000")
    result = llm.invoke("system prompt", [{"role": "user", "content": "bonjour"}])

    assert result == "reponse simulee"
    assert captured["url"] == "http://fake-gateway:8000/internal/llm/invoke"
    assert captured["json"] == {"system": "system prompt", "messages": [{"role": "user", "content": "bonjour"}]}
    assert "X-Internal-Key" in captured["headers"]
