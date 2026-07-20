"""Integration-level tests for /dev/token and /gdpr/* via a real FastAPI
TestClient — app.dev_token reads DEV_MODE and app.gdpr reads
MSANTE_DATA_DIR at import time (module-level constants), so both must be
set before app.main is first imported anywhere in the test session.
"""

import os
import tempfile

os.environ.setdefault("DEV_MODE", "true")
os.environ["MSANTE_DATA_DIR"] = tempfile.mkdtemp()

from fastapi.testclient import TestClient  # noqa: E402
from msante_storage import TenantStorage  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)


def test_dev_token_mints_a_bearer_token_with_tenant_claim():
    resp = client.get("/dev/token", params={"tenant_id": "tenant-a"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]


def test_gdpr_erase_and_audit_round_trip():
    token = client.get("/dev/token", params={"tenant_id": "tenant-gdpr-test"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # A key only exists once some sensitive content has actually been
    # encrypted for this tenant -- seed one event so there is a key to shred.
    TenantStorage("tenant-gdpr-test", data_dir=os.environ["MSANTE_DATA_DIR"]).append_event(
        "thread-1", "message", "nurse-1", "sensitive content"
    )

    erase_resp = client.post("/gdpr/erase", headers=headers)
    assert erase_resp.status_code == 200
    assert erase_resp.json() == {"tenant_id": "tenant-gdpr-test", "key_shredded": True}

    audit_resp = client.get("/gdpr/audit", headers=headers)
    assert audit_resp.status_code == 200
    actions = [row["action"] for row in audit_resp.json()["audit"]]
    assert "gdpr_erase" in actions
    assert "read_audit_log" in actions


def test_gdpr_endpoints_reject_requests_without_a_token():
    resp = client.post("/gdpr/erase")
    assert resp.status_code in (401, 422)  # 422: FastAPI rejects the missing required header itself


def test_erasing_one_tenant_does_not_affect_another():
    token_x = client.get("/dev/token", params={"tenant_id": "tenant-x"}).json()["access_token"]
    token_y = client.get("/dev/token", params={"tenant_id": "tenant-y"}).json()["access_token"]

    client.post("/gdpr/erase", headers={"Authorization": f"Bearer {token_x}"})

    audit_y = client.get("/gdpr/audit", headers={"Authorization": f"Bearer {token_y}"}).json()
    actions_y = [row["action"] for row in audit_y["audit"]]
    assert "gdpr_erase" not in actions_y
