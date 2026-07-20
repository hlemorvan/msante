"""RGPD endpoints: erasure via crypto-shredding, and the audit trail.

Both are tenant-scoped from the caller's own JWT — there is no path
parameter for tenant_id, so a token for tenant-a can never erase or read
tenant-b's audit log.
"""

from __future__ import annotations

import os

from fastapi import APIRouter, Depends

from msante_storage import TenantStorage

from .auth import Principal, get_principal

router = APIRouter()

DATA_DIR = os.environ.get("MSANTE_DATA_DIR", "data")


@router.post("/gdpr/erase")
def erase(principal: Principal = Depends(get_principal)):
    storage = TenantStorage(principal.tenant_id, data_dir=DATA_DIR)
    shredded = storage.erase(actor=principal.sub)
    return {"tenant_id": principal.tenant_id, "key_shredded": shredded}


@router.get("/gdpr/audit")
def audit(principal: Principal = Depends(get_principal)):
    storage = TenantStorage(principal.tenant_id, data_dir=DATA_DIR)
    storage.append_audit(actor=principal.sub, action="read_audit_log")
    return {"tenant_id": principal.tenant_id, "audit": storage.read_audit()}
