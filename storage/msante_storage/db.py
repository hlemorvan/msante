"""Append-only session storage, one SQLite file per tenant.

`data/{tenant_id}.db` holds three kinds of tables:
  - `events`       : one row per conversation event (message, tool_call,
                     interrupt, validation, conclusion). Sensitive `content`
                     is Fernet-encrypted per tenant before being stored.
  - `audit_log`     : who accessed/exported/erased what, when. Never encrypted
                     (it holds no patient content, only access metadata).
  - langgraph's own checkpoint tables, created independently by
    `langgraph-checkpoint-sqlite` against the *same file* (see agents/app/checkpoint.py).

Both `events` and `audit_log` have SQLite triggers that abort any UPDATE
or DELETE: append-only is enforced by the database itself, not just by
application convention.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from . import crypto

_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    thread_id TEXT NOT NULL,
    sub TEXT NOT NULL,
    event_type TEXT NOT NULL,
    content_ciphertext BLOB
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT
);

CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events
BEGIN SELECT RAISE(ABORT, 'events is append-only'); END;

CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events
BEGIN SELECT RAISE(ABORT, 'events is append-only'); END;

CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;

CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class TenantStorage:
    """All storage access for a single tenant. One instance == one SQLite file."""

    def __init__(self, tenant_id: str, data_dir: str | Path = "data"):
        self.tenant_id = tenant_id
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.data_dir / f"{tenant_id}.db"
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        # Deliberately NOT WAL: WAL relies on a shared-memory mmap of a
        # sidecar -shm file, which is unreliable across containers sharing
        # a Docker Desktop bind mount on Windows (discovered while testing
        # this prototype: cross-container opens of a WAL-mode db here
        # intermittently fail with "unable to open database file"). The
        # default rollback journal has lower write concurrency but is
        # portable across every filesystem this prototype runs on.
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    @contextmanager
    def _connection(self):
        """`sqlite3.Connection` used as a plain context manager only manages
        the transaction (commit/rollback) — it never closes the connection,
        which leaks a file handle per call. Wrap it so every call site gets
        both commit-on-success and a guaranteed close."""
        conn = self._connect()
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connection() as conn:
            conn.executescript(_SCHEMA)

    def append_event(self, thread_id: str, event_type: str, sub: str, content: str | None) -> int:
        """Insert one append-only event row. `content` (if any) is encrypted at rest."""
        ciphertext = crypto.encrypt(self.data_dir, self.tenant_id, content) if content is not None else None
        with self._connection() as conn:
            cur = conn.execute(
                "INSERT INTO events (ts, thread_id, sub, event_type, content_ciphertext) VALUES (?, ?, ?, ?, ?)",
                (_now(), thread_id, sub, event_type, ciphertext),
            )
            return cur.lastrowid

    def read_events(self, thread_id: str | None = None) -> list[dict]:
        """Decrypts content on read. If the tenant key was shredded, content is None
        but the structural columns (ts, event_type, thread_id, sub) are still returned."""
        query = "SELECT id, ts, thread_id, sub, event_type, content_ciphertext FROM events"
        params: tuple = ()
        if thread_id is not None:
            query += " WHERE thread_id = ?"
            params = (thread_id,)
        query += " ORDER BY id ASC"
        with self._connection() as conn:
            rows = conn.execute(query, params).fetchall()
        out = []
        for id_, ts, tid, sub, event_type, ciphertext in rows:
            content = crypto.decrypt(self.data_dir, self.tenant_id, ciphertext) if ciphertext is not None else None
            out.append(
                {
                    "id": id_,
                    "ts": ts,
                    "thread_id": tid,
                    "sub": sub,
                    "event_type": event_type,
                    "content": content,
                    "erased": ciphertext is not None and content is None,
                }
            )
        return out

    def append_audit(self, actor: str, action: str, detail: str = "") -> int:
        with self._connection() as conn:
            cur = conn.execute(
                "INSERT INTO audit_log (ts, actor, action, detail) VALUES (?, ?, ?, ?)",
                (_now(), actor, action, detail),
            )
            return cur.lastrowid

    def read_audit(self) -> list[dict]:
        with self._connection() as conn:
            rows = conn.execute(
                "SELECT id, ts, actor, action, detail FROM audit_log ORDER BY id ASC"
            ).fetchall()
        return [
            {"id": r[0], "ts": r[1], "actor": r[2], "action": r[3], "detail": r[4]} for r in rows
        ]

    def has_key(self) -> bool:
        return crypto.has_key(self.data_dir, self.tenant_id)

    def erase(self, actor: str) -> bool:
        """GDPR right to erasure via crypto-shredding: destroy the tenant's key.
        Rows are never deleted (append-only holds); their content becomes
        permanently unreadable. Logs the erasure itself to the audit trail."""
        shredded = crypto.shred_key(self.data_dir, self.tenant_id)
        self.append_audit(actor, "gdpr_erase", detail=f"key_shredded={shredded}")
        return shredded
