"""DEV ONLY: mints demo JWTs so the prototype can be exercised without a
real OIDC IdP. Only registered when DEV_MODE=true. In production this
route does not exist; tokens come from a real IdP login flow instead.
"""

from __future__ import annotations

import os

from fastapi import APIRouter

from .auth import mint_token

router = APIRouter()

DEV_MODE = os.environ.get("DEV_MODE", "false").lower() == "true"

if DEV_MODE:

    @router.get("/dev/token")
    def dev_token(tenant_id: str, sub: str = "demo-nurse"):
        return {"access_token": mint_token(sub=sub, tenant_id=tenant_id), "token_type": "bearer"}
