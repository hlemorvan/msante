from msante_storage import TenantStorage, crypto


def test_encrypt_then_decrypt_round_trips(tmp_path):
    a = TenantStorage("tenant-a", data_dir=tmp_path)
    event_id = a.append_event("thread-1", "message", "nurse-a", "patient reports fever 39C")

    events = a.read_events()
    assert len(events) == 1
    assert events[0]["id"] == event_id
    assert events[0]["content"] == "patient reports fever 39C"
    assert events[0]["erased"] is False


def test_erase_shreds_key_and_content_becomes_unreadable(tmp_path):
    a = TenantStorage("tenant-a", data_dir=tmp_path)
    a.append_event("thread-1", "message", "nurse-a", "patient reports fever 39C")

    assert a.has_key() is True
    a.erase(actor="nurse-a")
    assert a.has_key() is False

    events = a.read_events()
    assert len(events) == 1
    # structural log survives (audit requirement)
    assert events[0]["event_type"] == "message"
    assert events[0]["thread_id"] == "thread-1"
    # sensitive content is gone for good
    assert events[0]["content"] is None
    assert events[0]["erased"] is True


def test_erase_on_one_tenant_does_not_affect_the_other(tmp_path):
    a = TenantStorage("tenant-a", data_dir=tmp_path)
    b = TenantStorage("tenant-b", data_dir=tmp_path)

    a.append_event("thread-1", "message", "nurse-a", "tenant a secret")
    b.append_event("thread-1", "message", "nurse-b", "tenant b secret")

    a.erase(actor="nurse-a")

    assert a.read_events()[0]["content"] is None
    assert b.read_events()[0]["content"] == "tenant b secret"
    assert b.has_key() is True


def test_erase_is_recorded_in_the_audit_log(tmp_path):
    a = TenantStorage("tenant-a", data_dir=tmp_path)
    a.append_event("thread-1", "message", "nurse-a", "hello")
    a.erase(actor="nurse-a")

    audit = a.read_audit()
    assert any(row["action"] == "gdpr_erase" and row["actor"] == "nurse-a" for row in audit)


def test_decrypt_returns_none_after_key_removed_directly(tmp_path):
    # Exercises crypto.py directly, independent of TenantStorage.
    ciphertext = crypto.encrypt(tmp_path, "tenant-x", "sensitive")
    assert crypto.decrypt(tmp_path, "tenant-x", ciphertext) == "sensitive"

    crypto.shred_key(tmp_path, "tenant-x")
    assert crypto.decrypt(tmp_path, "tenant-x", ciphertext) is None
