"""FastAPI TestClient coverage for /invoke, /resume and /healthz.

app.main builds one long-lived GatewayLLM instance and one compiled-graph
builder at import time; both node closures (analyze/propose_action/conclude)
call methods on those same objects by reference, so patching the instance
method (`main_module.llm.invoke`) and the module-level tool factory
(`graph_module.make_get_patient_summary_tool`) redirects every call without
needing a real gateway or a real patient-record-service running.
"""

import os
import tempfile

os.environ.setdefault("MSANTE_DATA_DIR", tempfile.mkdtemp())

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import graph as graph_module  # noqa: E402
from app import main as main_module  # noqa: E402


class FakePatientTool:
    def invoke(self, args: dict) -> str:
        return '{"patientId": "p1", "allergies": ["No known allergies"]}'


@pytest.fixture(autouse=True)
def stub_dependencies(monkeypatch):
    monkeypatch.setattr(graph_module, "make_get_patient_summary_tool", lambda token: FakePatientTool())

    calls = {"n": 0}

    def fake_llm_invoke(system: str, messages: list[dict]) -> str:
        calls["n"] += 1
        if calls["n"] % 3 == 1:
            return "analysis stub"
        if calls["n"] % 3 == 2:
            return "proposal stub"
        return "conclusion stub"

    monkeypatch.setattr(main_module.llm, "invoke", fake_llm_invoke)


client = TestClient(main_module.app)


def test_invoke_returns_patient_lookup_analysis_proposal_and_interrupt():
    resp = client.post(
        "/invoke",
        json={
            "tenant_id": "tenant-main-test",
            "thread_id": "thread-1",
            "sub": "nurse-1",
            "message": "chest pain",
            "token": "fake-token",
        },
    )
    assert resp.status_code == 200
    events = resp.json()["events"]
    assert [e["type"] for e in events] == ["tool_call", "message", "tool_call", "interrupt", "done"]
    assert events[0]["name"] == "get_patient_summary"
    assert events[-1]["interrupted"] is True


def test_resume_returns_conclusion_then_done():
    client.post(
        "/invoke",
        json={
            "tenant_id": "tenant-main-resume",
            "thread_id": "thread-2",
            "sub": "nurse-1",
            "message": "persistent cough",
            "token": "fake-token",
        },
    )

    resume_resp = client.post(
        "/resume",
        json={
            "tenant_id": "tenant-main-resume",
            "thread_id": "thread-2",
            "sub": "nurse-1",
            "resume": {"decision": "approve", "comment": "ok"},
        },
    )
    assert resume_resp.status_code == 200
    events = resume_resp.json()["events"]
    assert events[0] == {"type": "message", "role": "assistant", "label": "conclusion", "content": "conclusion stub"}
    assert events[-1] == {"type": "done", "interrupted": False}


def test_healthz():
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
