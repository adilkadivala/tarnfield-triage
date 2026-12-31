"""Stand-in for Tarnfield's policy administration system (PAS).

Read side: account history lookup (existing insured, prior quotes, prior declines).
Write side: "push to policy system" creates a quote/decline record after a human decision.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Any

from app import db
from app.config import DATA_DIR


@lru_cache
def _accounts() -> list[dict[str, Any]]:
    return json.loads((DATA_DIR / "policy_system.json").read_text())["accounts"]


def _norm(name: str | None) -> str:
    name = (name or "").lower()
    name = re.sub(r"\b(llc|inc|corp|corporation|co|company|ltd|lp|the)\b", "", name)
    return re.sub(r"[^a-z0-9]", "", name)


def lookup(insured_name: str | None, fein: str | None) -> dict[str, Any]:
    fein_n = re.sub(r"\D", "", fein or "")
    for acct in _accounts():
        if fein_n and re.sub(r"\D", "", acct.get("fein", "")) == fein_n:
            return {"match": "fein", **acct}
        if _norm(acct["name"]) and _norm(acct["name"]) == _norm(insured_name):
            return {"match": "name", **acct}
    return {"match": None, "history": []}


def push_record(sub: dict[str, Any], user_email: str) -> dict[str, Any]:
    ext = sub.get("extracted") or {}
    record = {
        "pas_reference": f"PAS-{sub['id']}",
        "insured_name": ext.get("insured_name") or sub.get("insured_name"),
        "fein": ext.get("fein"),
        "transaction": {"QUOTE": "new_business_quote", "DECLINE": "declination", "REFER": "referral"}.get(
            sub.get("decision") or "", "unknown"),
        "decision": sub.get("decision"),
        "decided_by": sub.get("decided_by"),
        "locations": len(ext.get("locations") or []),
        "lines": ext.get("lines_requested"),
    }
    with db.tx() as c:
        c.execute("INSERT INTO policy_records (submission_id, ts, pushed_by, record_json) VALUES (?, ?, ?, ?)",
                  (sub["id"], db.now_iso(), user_email, json.dumps(record)))
    return record


def records_for(sub_id: str) -> list[dict[str, Any]]:
    rows = db.query("SELECT * FROM policy_records WHERE submission_id = ? ORDER BY id", (sub_id,))
    return [{**dict(r), "record": json.loads(r["record_json"])} for r in rows]
