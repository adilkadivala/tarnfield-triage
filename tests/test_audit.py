import sqlite3

import pytest

from app import audit, db


def test_chain_verifies_and_rows_are_append_only():
    audit.record("S1", "a@x", "assistant", "x", {"n": 1})
    audit.record("S1", "b@x", "underwriter", "y", {"n": 2.5, "nested": {"k": [1, 2]}})
    assert audit.verify_chain() == {"ok": True, "events_checked": 2, "head": audit.events_for("S1")[-1]["hash"]}
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        db.conn().execute("UPDATE audit_events SET actor = 'evil' WHERE seq = 1")
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        db.conn().execute("DELETE FROM audit_events")


def test_tampering_is_detected_even_if_triggers_are_dropped():
    for i in range(3):
        audit.record("S1", "a@x", "assistant", "x", {"n": i})
    c = db.conn()
    c.execute("DROP TRIGGER audit_no_update")
    c.execute("""UPDATE audit_events SET payload_json = '{"n":99}' WHERE seq = 2""")
    result = audit.verify_chain()
    assert result["ok"] is False and result["broken_at_seq"] == 2


def test_each_event_links_to_previous_hash():
    e1 = audit.record(None, "a", "system", "x", {})
    e2 = audit.record(None, "a", "system", "y", {})
    assert e1["prev_hash"] == audit.GENESIS
    assert e2["prev_hash"] == e1["hash"]
