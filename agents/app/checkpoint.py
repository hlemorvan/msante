"""One long-lived LangGraph SqliteSaver per tenant, bound to
`data/{tenant_id}.db` — the same file used by msante_storage for the
`events`/`audit_log` tables. LangGraph manages its own `checkpoints`/`writes`
tables in that file independently of ours.

Kept open for the process lifetime (a FastAPI app is long-running), closed
together on shutdown via the ExitStack.
"""

from __future__ import annotations

from contextlib import ExitStack
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver


class TenantCheckpointers:
    def __init__(self, data_dir: str | Path = "data"):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._stack = ExitStack()
        self._savers: dict[str, SqliteSaver] = {}

    def get(self, tenant_id: str) -> SqliteSaver:
        if tenant_id not in self._savers:
            db_path = self.data_dir / f"{tenant_id}.db"
            saver = self._stack.enter_context(SqliteSaver.from_conn_string(str(db_path)))
            saver.setup()
            # LangGraph's setup() unconditionally sets PRAGMA journal_mode=WAL
            # on its connection -- and journal_mode is a whole-file property,
            # not per-connection, so it silently re-enables WAL on this file
            # even though msante_storage.db deliberately avoids it (see that
            # module's docstring: WAL's shared-memory -shm file is flaky
            # across a Docker Desktop Windows bind mount). Force it back to
            # the portable rollback journal for the whole file.
            saver.conn.execute("PRAGMA journal_mode=DELETE")
            self._savers[tenant_id] = saver
        return self._savers[tenant_id]

    def close(self) -> None:
        self._stack.close()
        self._savers.clear()
