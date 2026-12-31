"""SQLite storage. One file, WAL mode. The audit table is append-only (enforced by triggers)."""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterator

from app.config import get_settings

_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS submissions (
    id TEXT PRIMARY KEY,
    received_at TEXT NOT NULL,
    broker_email TEXT,
    subject TEXT,
    insured_name TEXT,
    status TEXT NOT NULL,              -- inbox | processing | needs_info | ready | referred | decided | failed
    source TEXT NOT NULL,              -- seed | upload
    files_json TEXT NOT NULL,          -- [{filename, path, sha256, media_type, size}]
    email_body TEXT,
    extracted_json TEXT,               -- current Submission (after human edits)
    completeness_json TEXT,
    appetite_json TEXT,
    risk_json TEXT,
    broker_request_json TEXT,
    pas_json TEXT,
    error TEXT,
    run_progress TEXT,
    assigned_to TEXT,
    decision TEXT,
    decided_by TEXT,
    decided_at TEXT,
    decision_reason TEXT,
    first_response_at TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    submission_id TEXT,
    ts TEXT NOT NULL,
    actor TEXT NOT NULL,
    actor_role TEXT NOT NULL,
    event_type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    prev_hash TEXT NOT NULL,
    hash TEXT NOT NULL UNIQUE
);
CREATE INDEX IF NOT EXISTS idx_audit_sub ON audit_events(submission_id, seq);

CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_events
BEGIN SELECT RAISE(ABORT, 'audit_events is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_events
BEGIN SELECT RAISE(ABORT, 'audit_events is append-only'); END;

CREATE TABLE IF NOT EXISTS llm_usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    day TEXT NOT NULL,
    user_email TEXT NOT NULL,
    submission_id TEXT,
    agent TEXT NOT NULL,
    model TEXT NOT NULL,
    input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    cost_usd REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day TEXT NOT NULL,
    user_email TEXT NOT NULL,
    submission_id TEXT NOT NULL,
    started_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS outbox (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    submission_id TEXT NOT NULL,
    ts TEXT NOT NULL,
    sent_by TEXT NOT NULL,
    to_addr TEXT NOT NULL,
    subject TEXT NOT NULL,
    body TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS policy_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    submission_id TEXT NOT NULL,
    ts TEXT NOT NULL,
    pushed_by TEXT NOT NULL,
    record_json TEXT NOT NULL
);
"""


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def today() -> str:
    return datetime.now(UTC).date().isoformat()


def _connect() -> sqlite3.Connection:
    path = get_settings().database_path
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False, timeout=30, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


_conn: sqlite3.Connection | None = None


def conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = _connect()
        _conn.executescript(SCHEMA)
    return _conn


def reset_connection() -> None:
    """Used by tests to point at a fresh database file."""
    global _conn
    with _lock:
        if _conn is not None:
            _conn.close()
        _conn = None


@contextmanager
def tx() -> Iterator[sqlite3.Connection]:
    with _lock:
        c = conn()
        try:
            c.execute("BEGIN IMMEDIATE")
            yield c
            c.execute("COMMIT")
        except Exception:
            c.execute("ROLLBACK")
            raise


def query(sql: str, params: tuple | list = ()) -> list[sqlite3.Row]:
    with _lock:
        return conn().execute(sql, params).fetchall()


def query_one(sql: str, params: tuple | list = ()) -> sqlite3.Row | None:
    with _lock:
        return conn().execute(sql, params).fetchone()


# ---- submissions -------------------------------------------------------

JSON_COLS = {
    "files_json", "extracted_json", "completeness_json", "appetite_json", "risk_json",
    "broker_request_json", "pas_json",
}


def get_submission(sub_id: str) -> dict[str, Any] | None:
    row = query_one("SELECT * FROM submissions WHERE id = ?", (sub_id,))
    return decode_submission(row) if row else None


def decode_submission(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    for col in JSON_COLS:
        d[col.removesuffix("_json")] = json.loads(d[col]) if d.get(col) else None
    return d


def list_submissions() -> list[dict[str, Any]]:
    return [decode_submission(r) for r in query("SELECT * FROM submissions ORDER BY received_at DESC")]


def update_submission(sub_id: str, **fields: Any) -> None:
    if not fields:
        return
    cols, vals = [], []
    for k, v in fields.items():
        if k in JSON_COLS and v is not None and not isinstance(v, str):
            v = json.dumps(v)
        cols.append(f"{k} = ?")
        vals.append(v)
    cols.append("updated_at = ?")
    vals.append(now_iso())
    vals.append(sub_id)
    with tx() as c:
        c.execute(f"UPDATE submissions SET {', '.join(cols)} WHERE id = ?", vals)


def insert_submission(**fields: Any) -> None:
    fields.setdefault("updated_at", now_iso())
    for k in list(fields):
        if k in JSON_COLS and fields[k] is not None and not isinstance(fields[k], str):
            fields[k] = json.dumps(fields[k])
    keys = ", ".join(fields)
    marks = ", ".join("?" for _ in fields)
    with tx() as c:
        c.execute(f"INSERT INTO submissions ({keys}) VALUES ({marks})", list(fields.values()))
