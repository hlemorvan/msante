import time

import jwt
import pytest
from fastapi import HTTPException

from app.auth import JWT_ALGORITHM, JWT_ISSUER, JWT_SECRET, get_principal, mint_token, verify_token


def test_valid_token_round_trips():
    token = mint_token(sub="nurse-1", tenant_id="tenant-a")
    principal = verify_token(token)
    assert principal.sub == "nurse-1"
    assert principal.tenant_id == "tenant-a"


def test_get_principal_sets_the_raw_token_for_downstream_propagation():
    token = mint_token(sub="nurse-1", tenant_id="tenant-a")
    principal = get_principal(authorization=f"Bearer {token}")
    assert principal.token == token


def test_get_principal_rejects_a_non_bearer_authorization_header():
    with pytest.raises(HTTPException) as exc_info:
        get_principal(authorization="Basic dXNlcjpwYXNz")
    assert exc_info.value.status_code == 401


def test_tampered_signature_is_rejected():
    token = mint_token(sub="nurse-1", tenant_id="tenant-a")
    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
    with pytest.raises(HTTPException) as exc_info:
        verify_token(tampered)
    assert exc_info.value.status_code == 401


def test_wrong_secret_is_rejected():
    now = int(time.time())
    forged = jwt.encode(
        {"sub": "attacker", "tenant_id": "tenant-a", "iss": JWT_ISSUER, "iat": now, "exp": now + 3600},
        "wrong-secret",
        algorithm=JWT_ALGORITHM,
    )
    with pytest.raises(HTTPException) as exc_info:
        verify_token(forged)
    assert exc_info.value.status_code == 401


def test_missing_tenant_claim_is_rejected():
    now = int(time.time())
    token = jwt.encode(
        {"sub": "nurse-1", "iss": JWT_ISSUER, "iat": now, "exp": now + 3600},
        JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )
    with pytest.raises(HTTPException) as exc_info:
        verify_token(token)
    assert exc_info.value.status_code == 401


def test_expired_token_is_rejected():
    now = int(time.time())
    token = jwt.encode(
        {"sub": "nurse-1", "tenant_id": "tenant-a", "iss": JWT_ISSUER, "iat": now - 7200, "exp": now - 3600},
        JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )
    with pytest.raises(HTTPException) as exc_info:
        verify_token(token)
    assert exc_info.value.status_code == 401
