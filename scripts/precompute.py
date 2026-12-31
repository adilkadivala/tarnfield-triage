"""Run the real agents on the seeded inbox and save the results as data/precomputed/<id>.json.

The public demo loads these on first boot, so reviewers see real Claude output without spending
on every visit. One submission (SUB-24107, the conflicting-values brewery with a prompt-injection
line in its spreadsheet) is left un-run for a live demo.

    ANTHROPIC_API_KEY=... uv run python scripts/precompute.py [SUB-24101 ...]
Costs roughly $0.30-0.60 per submission at Opus 5.6 list prices.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["DATABASE_PATH"] = str(Path(tempfile.mkdtemp()) / "precompute.sqlite")
os.environ.setdefault("DAILY_BUDGET_USD", "20")

from app import audit, db  # noqa: E402
from app.agents.graph import run_triage  # noqa: E402
from app.seed import PRECOMPUTED, ingest_email, INBOX  # noqa: E402

LIVE_DEMO = {"SUB-24107"}
FIELDS = ["insured_name", "status", "extracted_json", "completeness_json", "appetite_json", "risk_json",
          "broker_request_json", "pas_json", "run_progress"]
KEEP_EVENTS = {"triage_started", "agent_output", "deterministic_checks", "triage_completed"}


def main(ids: list[str]) -> None:
    PRECOMPUTED.mkdir(parents=True, exist_ok=True)
    for d in sorted(INBOX.iterdir()):
        if (d / "message.eml").exists():
            ingest_email(d.name, d / "message.eml", d / "files")
    targets = ids or [d.name for d in sorted(INBOX.iterdir()) if d.name not in LIVE_DEMO]
    total = 0.0
    for sid in targets:
        print(f"running {sid} ...", flush=True)
        run_triage(sid, "system:precompute", "system")
        row = dict(db.query_one(f"SELECT {', '.join(FIELDS)} FROM submissions WHERE id = ?", (sid,)))
        events = [e for e in audit.events_for(sid) if e["event_type"] in KEEP_EVENTS]
        cost = sum(e["payload"]["meta"]["cost_usd"] for e in events if e["event_type"] == "agent_output")
        total += cost
        snap = {"fields": row, "events": [{k: e[k] for k in ("ts", "actor", "actor_role", "event_type", "payload")}
                                          for e in events]}
        (PRECOMPUTED / f"{sid}.json").write_text(json.dumps(snap, indent=1, default=str))
        risk = json.loads(row["risk_json"])
        print(f"  {row['status']}: {risk['recommendation']} ({risk['confidence']}) cost ${cost:.3f}")
    print(f"total ${total:.2f}")


if __name__ == "__main__":
    main(sys.argv[1:])
