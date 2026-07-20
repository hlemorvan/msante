import pytest
from fastapi import HTTPException

from app.router import AgentTarget, TENANT_OVERRIDES, USE_CASE_REGISTRY, resolve_agent


def test_known_use_case_resolves_to_registered_agent():
    target = resolve_agent("tenant-a", "nurse-triage")
    assert target is USE_CASE_REGISTRY["nurse-triage"]


def test_unknown_use_case_raises_404():
    with pytest.raises(HTTPException) as exc_info:
        resolve_agent("tenant-a", "does-not-exist")
    assert exc_info.value.status_code == 404


def test_tenant_override_takes_precedence():
    override = AgentTarget(base_url="http://special-agent:9000")
    TENANT_OVERRIDES["tenant-special"] = {"nurse-triage": override}
    try:
        assert resolve_agent("tenant-special", "nurse-triage") is override
        # other tenants are unaffected by the override
        assert resolve_agent("tenant-a", "nurse-triage") is USE_CASE_REGISTRY["nurse-triage"]
    finally:
        del TENANT_OVERRIDES["tenant-special"]
