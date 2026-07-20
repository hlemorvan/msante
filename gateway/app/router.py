"""Routes a session to an agent based on (tenant_id, use_case).

Only one agent is registered for this prototype ("nurse-triage"), but the
lookup mechanism — including a per-tenant override hook — is real: adding
a second use case or giving one tenant a different agent version is a
registry entry, not a rewrite of the routing logic.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from fastapi import HTTPException

AGENTS_SERVICE_URL = os.environ.get("AGENTS_SERVICE_URL", "http://localhost:8100")


@dataclass
class AgentTarget:
    base_url: str


USE_CASE_REGISTRY: dict[str, AgentTarget] = {
    "nurse-triage": AgentTarget(base_url=AGENTS_SERVICE_URL),
}

# tenant_id -> use_case -> AgentTarget override. Empty for the demo; exists so
# a tenant can be pinned to a different agent deployment without touching
# the resolution call site.
TENANT_OVERRIDES: dict[str, dict[str, AgentTarget]] = {}


def resolve_agent(tenant_id: str, use_case: str) -> AgentTarget:
    tenant_specific = TENANT_OVERRIDES.get(tenant_id, {})
    if use_case in tenant_specific:
        return tenant_specific[use_case]
    if use_case not in USE_CASE_REGISTRY:
        raise HTTPException(status_code=404, detail=f"unknown use_case '{use_case}'")
    return USE_CASE_REGISTRY[use_case]
