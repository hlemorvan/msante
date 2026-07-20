"""Per-tenant encryption at rest + crypto-shredding for GDPR erasure.

Design: the Fernet key for a tenant lives in its own file, physically
separate from the SQLite database holding the ciphertext. "Right to
erasure" = destroy the key file. The encrypted rows are left untouched
in the database (append-only is preserved), but become permanently
undecryptable. In production the key would live in a KMS (e.g. AWS KMS,
GCP KMS, Vault transit) instead of a local file, but the shredding
semantics are identical: destroy the key material, not the ciphertext.
"""

from __future__ import annotations

from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken


def _key_path(data_dir: str | Path, tenant_id: str) -> Path:
    return Path(data_dir) / "keys" / f"{tenant_id}.key"


def has_key(data_dir: str | Path, tenant_id: str) -> bool:
    return _key_path(data_dir, tenant_id).exists()


def get_or_create_key(data_dir: str | Path, tenant_id: str) -> bytes:
    path = _key_path(data_dir, tenant_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return path.read_bytes()
    key = Fernet.generate_key()
    path.write_bytes(key)
    return key


def encrypt(data_dir: str | Path, tenant_id: str, plaintext: str) -> bytes:
    key = get_or_create_key(data_dir, tenant_id)
    return Fernet(key).encrypt(plaintext.encode("utf-8"))


def decrypt(data_dir: str | Path, tenant_id: str, ciphertext: bytes) -> str | None:
    """Returns None if the key was shredded (erased tenant) or the token is invalid."""
    path = _key_path(data_dir, tenant_id)
    if not path.exists():
        return None
    key = path.read_bytes()
    try:
        return Fernet(key).decrypt(ciphertext).decode("utf-8")
    except InvalidToken:
        return None


def shred_key(data_dir: str | Path, tenant_id: str) -> bool:
    """Crypto-shred: irreversibly destroy the tenant's key. Returns True if a key existed."""
    path = _key_path(data_dir, tenant_id)
    if not path.exists():
        return False
    path.unlink()
    return True
