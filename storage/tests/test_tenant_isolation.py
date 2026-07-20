import sqlite3

import pytest

from msante_storage import TenantStorage


def test_each_tenant_gets_its_own_sqlite_file(tmp_path):
    a = TenantStorage("tenant-a", data_dir=tmp_path)
    b = TenantStorage("tenant-b", data_dir=tmp_path)

    assert a.db_path != b.db_path
    assert a.db_path.name == "tenant-a.db"
    assert b.db_path.name == "tenant-b.db"
    assert a.db_path.exists() and b.db_path.exists()


def test_writing_to_one_tenant_does_not_touch_the_other(tmp_path):
    a = TenantStorage("tenant-a", data_dir=tmp_path)
    b = TenantStorage("tenant-b", data_dir=tmp_path)

    a.append_event("thread-1", "message", "nurse-a", "patient complains of chest pain")

    assert len(a.read_events()) == 1
    assert len(b.read_events()) == 0

    # Directly inspect tenant-b's file with a raw sqlite3 connection: it has
    # the events table (schema is created per-tenant) but zero rows from tenant-a.
    conn = sqlite3.connect(b.db_path)
    rows = conn.execute("SELECT count(*) FROM events").fetchone()
    assert rows[0] == 0
    conn.close()


def test_tenant_keys_are_separate_files(tmp_path):
    a = TenantStorage("tenant-a", data_dir=tmp_path)
    b = TenantStorage("tenant-b", data_dir=tmp_path)

    a.append_event("thread-1", "message", "nurse-a", "secret content for a")
    b.append_event("thread-1", "message", "nurse-b", "secret content for b")

    key_a = tmp_path / "keys" / "tenant-a.key"
    key_b = tmp_path / "keys" / "tenant-b.key"
    assert key_a.exists() and key_b.exists()
    assert key_a.read_bytes() != key_b.read_bytes()


def test_events_table_rejects_update_and_delete(tmp_path):
    a = TenantStorage("tenant-a", data_dir=tmp_path)
    a.append_event("thread-1", "message", "nurse-a", "hello")

    conn = sqlite3.connect(a.db_path)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE events SET event_type = 'tampered' WHERE id = 1")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("DELETE FROM events WHERE id = 1")
    conn.close()
