"""Tamper-evident audit trail.

Every event is one row in `audit_events`. Each row stores the SHA-256 of
(previous row hash + canonical JSON of this row), so editing or removing any row breaks the chain
from that point on. SQLite triggers also refuse UPDATE and DELETE on the table.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from app import db

GENESIS = "0" * 64


def canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def _row_hash(prev_hash: str, body: dict[str, Any]) -> str:
    return hashlib.sha256((prev_hash + canonical(body)).encode()).hexdigest()


def record(
    submission_id: str | None,
    actor: str,
    actor_role: str,
    event_type: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    ts = db.now_iso()
    with db.tx() as c:
        last = c.execute("SELECT hash FROM audit_events ORDER BY seq DESC LIMIT 1").fetchone()
        prev = last["hash"] if last else GENESIS
        body = {
            "submission_id": submission_id,
            "ts": ts,
            "actor": actor,
            "actor_role": actor_role,
            "event_type": event_type,
            "payload": payload,
        }
        h = _row_hash(prev, body)
        cur = c.execute(
            "INSERT INTO audit_events (submission_id, ts, actor, actor_role, event_type, payload_json, prev_hash, hash)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (submission_id, ts, actor, actor_role, event_type, canonical(payload), prev, h),
        )
        return {**body, "seq": cur.lastrowid, "prev_hash": prev, "hash": h}


def _decode(row) -> dict[str, Any]:
    d = dict(row)
    d["payload"] = json.loads(d.pop("payload_json"))
    return d


def events_for(submission_id: str) -> list[dict[str, Any]]:
    rows = db.query("SELECT * FROM audit_events WHERE submission_id = ? ORDER BY seq", (submission_id,))
    return [_decode(r) for r in rows]


def all_events(limit: int = 500) -> list[dict[str, Any]]:
    rows = db.query("SELECT * FROM audit_events ORDER BY seq DESC LIMIT ?", (limit,))
    return [_decode(r) for r in rows]


def verify_chain() -> dict[str, Any]:
    """Recompute every hash from the first event. Returns ok + the first broken seq, if any."""
    prev = GENESIS
    count = 0
    for row in db.query("SELECT * FROM audit_events ORDER BY seq"):
        e = _decode(row)
        body = {k: e[k] for k in ("submission_id", "ts", "actor", "actor_role", "event_type", "payload")}
        if e["prev_hash"] != prev or _row_hash(prev, body) != e["hash"]:
            return {"ok": False, "events_checked": count, "broken_at_seq": e["seq"]}
        prev = e["hash"]
        count += 1
    return {"ok": True, "events_checked": count, "head": prev}


def export_record(submission_id: str) -> dict[str, Any]:
    """The full decision record for one submission, for regulators and internal audit."""
    sub = db.get_submission(submission_id)
    if sub is None:
        raise KeyError(submission_id)
    events = events_for(submission_id)
    return {
        "record_type": "tarnfield.submission_decision_record.v1",
        "generated_at": db.now_iso(),
        "submission_id": submission_id,
        "insured_name": sub["insured_name"],
        "received_at": sub["received_at"],
        "status": sub["status"],
        "inputs": sub["files"],
        "agent_recommendation": (sub["risk"] or {}).get("recommendation"),
        "human_decision": {
            "decision": sub["decision"],
            "decided_by": sub["decided_by"],
            "decided_at": sub["decided_at"],
            "reason": sub["decision_reason"],
        },
        "events": events,
        "chain_verification": verify_chain(),
    }
