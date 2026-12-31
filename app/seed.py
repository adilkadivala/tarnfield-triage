"""Load the shared-inbox stand-in and any precomputed agent runs into a fresh database.

Precomputed runs are real Claude outputs captured by scripts/precompute.py, so the public demo shows
agent results without spending on every page view. Their audit events say `precomputed: true` and keep
the original model, prompt version, token counts and timestamp.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from app import audit, db
from app.config import DATA_DIR
from app.documents import file_meta, parse_eml

log = logging.getLogger(__name__)

INBOX = DATA_DIR / "inbox"
PRECOMPUTED = DATA_DIR / "precomputed"

# Demo history so the dashboard and audit views are not empty. Clearly marked `seeded_demo: true`.
SEEDED_DECISIONS = [
    {"id": "SUB-24102", "decision": "QUOTE", "by": "marcus.bell@tarnfield.example", "role": "underwriter",
     "reason": "Clean dental group, 7% loss ratio over five years, existing umbrella insured. Quote package at "
               "expiring terms; no sprinkler subjectivity needed at these values."},
    {"id": "SUB-24105", "decision": "DECLINE", "by": "elena.ortiz@tarnfield.example", "role": "underwriter",
     "reason": "Fireworks manufacture and storage is a prohibited class (CLASS-01). Fast decline so the broker "
               "can place elsewhere."},
]


def ingest_email(sub_id: str, eml: Path, files_dir: Path, source: str = "seed") -> None:
    e = parse_eml(eml)
    try:
        received = parsedate_to_datetime(e["date"]).astimezone(timezone.utc).isoformat(timespec="seconds")
    except (TypeError, ValueError):
        received = datetime.now(timezone.utc).isoformat(timespec="seconds")
    files = [file_meta(p) for p in sorted(files_dir.iterdir()) if p.is_file()]
    db.insert_submission(
        id=sub_id, received_at=received, broker_email=e["from"], subject=e["subject"], status="inbox",
        source=source, files_json=files, email_body=e["body"],
    )
    audit.record(sub_id, "system:inbox", "system", "email_received", {
        "from": e["from"], "subject": e["subject"], "received_at": received,
        "files": [{"filename": f["filename"], "sha256": f["sha256"], "size": f["size"]} for f in files],
    })


def apply_precomputed(sub_id: str) -> bool:
    path = PRECOMPUTED / f"{sub_id}.json"
    if not path.exists():
        return False
    snap = json.loads(path.read_text())
    fields = snap["fields"]
    db.update_submission(sub_id, **fields)
    for ev in snap["events"]:
        payload = {**ev["payload"], "precomputed": True, "originally_recorded_at": ev["ts"]}
        audit.record(sub_id, ev["actor"], ev["actor_role"], ev["event_type"], payload)
    return True


def seed_if_empty() -> None:
    if db.query_one("SELECT 1 FROM submissions LIMIT 1"):
        return
    if not INBOX.exists():
        log.warning("no inbox at %s", INBOX)
        return
    for d in sorted(INBOX.iterdir()):
        if (d / "message.eml").exists():
            ingest_email(d.name, d / "message.eml", d / "files")
            apply_precomputed(d.name)
    for s in SEEDED_DECISIONS:
        sub = db.get_submission(s["id"])
        if not sub or not sub.get("risk"):
            continue
        rec = sub["risk"]["recommendation"]
        ts = db.now_iso()
        db.update_submission(s["id"], status="decided", decision=s["decision"], decided_by=s["by"], decided_at=ts,
                             decision_reason=s["reason"], first_response_at=ts)
        audit.record(s["id"], s["by"], s["role"], "decision_recorded", {
            "decision": s["decision"], "reason": s["reason"], "agent_recommendation": rec,
            "agrees_with_agent": rec == s["decision"], "seeded_demo": True,
        })
