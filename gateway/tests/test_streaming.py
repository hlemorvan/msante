"""Exercises POST /agent/stream by monkeypatching httpx.Client so no real
agents service is needed -- both invoke() and resume() are dispatched to
depending on whether the request body carries a `resume` key.
"""

import httpx
from fastapi.testclient import TestClient

from app.auth import mint_token
from app.main import app

client = TestClient(app)
TOKEN = mint_token(sub="nurse-1", tenant_id="tenant-a")
HEADERS = {"Authorization": f"Bearer {TOKEN}"}


class FakeResponse:
    def __init__(self, payload: dict):
        self._payload = payload

    def raise_for_status(self) -> None:
        pass

    def json(self) -> dict:
        return self._payload


class FakeHttpxClient:
    """Stand-in for `httpx.Client` used as a context manager in streaming.py."""

    last_call: dict = {}

    def __init__(self, timeout=None):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def post(self, url, json=None):
        FakeHttpxClient.last_call = {"url": url, "json": json}
        if "/resume" in url:
            events = [{"type": "message", "role": "assistant", "label": "conclusion", "content": "concluded"}]
        else:
            events = [{"type": "message", "role": "assistant", "content": "analysis"}]
        events.append({"type": "done", "interrupted": "/resume" not in url})
        return FakeResponse({"events": events})


def test_agent_stream_dispatches_to_invoke_and_forwards_the_token(monkeypatch):
    monkeypatch.setattr(httpx, "Client", FakeHttpxClient)

    resp = client.post(
        "/agent/stream",
        json={"use_case": "nurse-triage", "message": "chest pain"},
        headers=HEADERS,
    )

    assert resp.status_code == 200
    assert "event: state_update" in resp.text
    assert "event: message" in resp.text
    assert "event: done" in resp.text
    assert FakeHttpxClient.last_call["url"].endswith("/invoke")
    assert FakeHttpxClient.last_call["json"]["token"] == TOKEN
    assert FakeHttpxClient.last_call["json"]["sub"] == "nurse-1"


def test_agent_stream_dispatches_to_resume_when_resume_payload_present(monkeypatch):
    monkeypatch.setattr(httpx, "Client", FakeHttpxClient)

    resp = client.post(
        "/agent/stream",
        json={"use_case": "nurse-triage", "thread_id": "thread-1", "resume": {"decision": "approve"}},
        headers=HEADERS,
    )

    assert resp.status_code == 200
    assert "concluded" in resp.text
    assert FakeHttpxClient.last_call["url"].endswith("/resume")
    assert FakeHttpxClient.last_call["json"]["resume"] == {"decision": "approve"}


def test_agent_stream_rejects_unknown_use_case(monkeypatch):
    monkeypatch.setattr(httpx, "Client", FakeHttpxClient)

    resp = client.post(
        "/agent/stream",
        json={"use_case": "does-not-exist", "message": "x"},
        headers=HEADERS,
    )

    assert resp.status_code == 404
