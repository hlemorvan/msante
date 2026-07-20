"""Mock OIDC: a hand-signed JWT stands in for a real IdP token, but the
signature verification and tenant-claim extraction below are real — this
is not hardcoded. Swapping in a real IdP later means replacing
`verify_token`'s HS256-shared-secret check with a JWKS fetch + RS256
verification; the `Principal` contract (sub, tenant_id) stays the same.
"""

from __future__ import annotations

import os
import time

import jwt
from fastapi import Header, HTTPException

JWT_SECRET = os.environ.get("JWT_SECRET", "dev-mock-oidc-secret-change-me-in-prod")
JWT_ALGORITHM = "HS256"
JWT_ISSUER = "mock-oidc-msante"


class Principal:
    def __init__(self, sub: str, tenant_id: str):
        self.sub = sub
        self.tenant_id = tenant_id
        # Raw bearer token, set by get_principal() below. Propagated to the
        # agents service so tools that call other internal services on the
        # nurse's behalf (see legacy-java/patient-record-service) can reuse
        # the same session JWT rather than requiring a second auth flow.
        self.token: str | None = None


def mint_token(sub: str, tenant_id: str, ttl_seconds: int = 3600) -> str:
    now = int(time.time())
    payload = {
        "sub": sub,
        "tenant_id": tenant_id,
        "iss": JWT_ISSUER,
        "iat": now,
        "exp": now + ttl_seconds,
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def verify_token(token: str) -> Principal:
    try:
        payload = jwt.decode(
            token, JWT_SECRET, algorithms=[JWT_ALGORITHM], issuer=JWT_ISSUER
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="invalid token")

    tenant_id = payload.get("tenant_id")
    sub = payload.get("sub")
    if not tenant_id or not sub:
        raise HTTPException(status_code=401, detail="token missing tenant_id or sub claim")
    return Principal(sub=sub, tenant_id=tenant_id)


def get_principal(authorization: str = Header(...)) -> Principal:
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="missing bearer token")
    token = authorization[len("Bearer "):]
    principal = verify_token(token)
    principal.token = token
    return principal
