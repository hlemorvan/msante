from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_healthz():
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_copilotkit_bootstrap_stub_returns_empty_json():
    resp = client.post("/copilotkit")
    assert resp.status_code == 200
    assert resp.json() == {}


def test_copilotkit_info_stub_returns_an_empty_agents_map():
    # The <CopilotKit> provider does Object.entries(response.agents) on this
    # endpoint's body; an empty map, not an empty object, avoids its
    # "Cannot convert undefined or null to object" crash.
    resp = client.get("/copilotkit/info")
    assert resp.status_code == 200
    assert resp.json() == {"agents": {}}
