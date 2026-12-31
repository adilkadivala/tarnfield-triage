"""Business actions taken by people. Each one checks permissions and writes an audit event.

Kept separate from the web layer so the rules (who may decide, authority limits, immutability of a
decision) are tested directly.
"""

from __future__ import annotations

import copy
import statistics
import threading
from collections import Counter
from datetime import datetime
from typing import Any

from app import appetite, audit, db, policy_system
from app.auth import CAN_DECIDE, CAN_WORK, Session
from app.llm import BudgetExceeded, check_budget, check_user_quota, spend_today
from app.config import get_settings


# Tests set this to False so agent runs finish before the test's database is torn down.
RUN_IN_BACKGROUND = True


class ActionError(Exception):
    """Raised for a rule a person broke; the message is shown to them."""


def _require(session: Session, roles: set[str], what: str) -> None:
    if session.role not in roles:
        raise ActionError(f"{session.acting.title}s cannot {what}.")


def _sub(sub_id: str) -> dict[str, Any]:
    sub = db.get_submission(sub_id)
    if sub is None:
        raise ActionError("Submission not found.")
    return sub


# ---- triage ---------------------------------------------------------------

def start_triage(session: Session, sub_id: str, reassess: bool = False, background: bool | None = None) -> None:
    _require(session, CAN_WORK, "run the agents")
    sub = _sub(sub_id)
    if sub["status"] == "processing":
        raise ActionError("The agents are already working on this submission.")
    if sub["status"] == "decided":
        raise ActionError("This submission is decided. Its record is closed.")
    if reassess and not sub.get("extracted"):
        raise ActionError("Nothing to re-assess yet. Run intake first.")
    try:
        check_budget()
        check_user_quota(session.login.email)
    except BudgetExceeded as e:
        raise ActionError(str(e)) from e
    with db.tx() as c:
        c.execute("INSERT INTO pipeline_runs (day, user_email, submission_id, started_at) VALUES (?, ?, ?, ?)",
                  (db.today(), session.login.email, sub_id, db.now_iso()))

    from app.agents.graph import run_triage

    def job():
        try:
            run_triage(sub_id, session.actor_label, session.role, reassess=reassess)
        except Exception:
            pass  # run_triage records the failure on the submission and in the audit trail

    if background is None:
        background = RUN_IN_BACKGROUND
    if background:
        threading.Thread(target=job, daemon=True).start()
    else:
        run_triage(sub_id, session.actor_label, session.role, reassess=reassess)


# ---- human edits to extracted data -----------------------------------------

NUMERIC_TOP = {"years_in_business": int, "annual_revenue_usd": float, "employees": int,
               "gl_limit_per_occurrence": float, "gl_limit_aggregate": float}
TEXT_TOP = {"insured_name", "dba", "mailing_address", "primary_state", "fein", "naics_code",
            "business_description", "requested_effective_date"}
NUMERIC_LOC = {"year_built": int, "stories": int, "square_feet": int, "protection_class": int,
               "building_value": float, "contents_value": float, "business_income_value": float, "tiv": float,
               "distance_to_coast_miles": float, "roof_updated_year": int, "electrical_updated_year": int}
TEXT_LOC = {"address", "city", "state", "county", "occupancy", "construction", "sprinklered"}


def _coerce(kind, raw: str):
    raw = raw.strip().replace(",", "").replace("$", "")
    if raw == "":
        return None
    try:
        return kind(float(raw)) if kind is int else kind(raw)
    except ValueError as e:
        raise ActionError(f"'{raw}' is not a number.") from e


def edit_fields(session: Session, sub_id: str, form: dict[str, str], note: str) -> list[dict[str, Any]]:
    _require(session, CAN_WORK, "correct extracted data")
    sub = _sub(sub_id)
    if sub["status"] in ("decided", "processing"):
        raise ActionError("Extracted data can't be changed while the agents run or after a decision.")
    ext = copy.deepcopy(sub["extracted"] or {})
    changes = []
    for key, raw in form.items():
        if key.startswith("top."):
            field = key[4:]
            if field in NUMERIC_TOP:
                new = _coerce(NUMERIC_TOP[field], raw)
            elif field in TEXT_TOP:
                new = raw.strip() or None
            else:
                continue
            if ext.get(field) != new:
                changes.append({"field": field, "before": ext.get(field), "after": new})
                ext[field] = new
        elif key.startswith("loc."):
            _, n, field = key.split(".", 2)
            loc = next((l for l in ext.get("locations", []) if str(l["loc_no"]) == n), None)
            if loc is None:
                continue
            if field in NUMERIC_LOC:
                new = _coerce(NUMERIC_LOC[field], raw)
            elif field in TEXT_LOC:
                new = raw.strip() or None
                if field == "sprinklered" and new not in ("full", "partial", "none", "unknown"):
                    raise ActionError("Sprinklered must be full, partial, none or unknown.")
            else:
                continue
            if loc.get(field) != new:
                changes.append({"field": f"locations[{n}].{field}", "before": loc.get(field), "after": new})
                loc[field] = new
    if not changes:
        raise ActionError("No changes to save.")
    if len(note.strip()) < 5:
        raise ActionError("Say where the corrected value came from (for example 'broker email 12/30').")
    db.update_submission(sub_id, extracted_json=ext, insured_name=ext.get("insured_name"))
    audit.record(sub_id, session.actor_label, session.role, "human_edit", {"changes": changes, "note": note.strip()})
    return changes


# ---- broker request ------------------------------------------------------

def send_broker_request(session: Session, sub_id: str, to_addr: str, subject: str, body: str) -> None:
    _require(session, CAN_WORK, "send broker requests")
    sub = _sub(sub_id)
    if not to_addr or "@" not in to_addr or not body.strip():
        raise ActionError("A recipient and a message are required.")
    drafted = (sub.get("broker_request") or {}).get("body", "")
    ts = db.now_iso()
    with db.tx() as c:
        c.execute("INSERT INTO outbox (submission_id, ts, sent_by, to_addr, subject, body) VALUES (?, ?, ?, ?, ?, ?)",
                  (sub_id, ts, session.actor_label, to_addr, subject, body))
    fields: dict[str, Any] = {}
    if sub["status"] == "ready":
        fields["status"] = "needs_info"  # waiting on the broker; referred and decided files keep their status
    if not sub.get("first_response_at"):
        fields["first_response_at"] = ts
    db.update_submission(sub_id, **fields)
    audit.record(sub_id, session.actor_label, session.role, "broker_request_sent", {
        "to": to_addr, "subject": subject, "body": body, "edited_from_agent_draft": body.strip() != drafted.strip(),
    })


# ---- decisions -------------------------------------------------------------

def record_decision(session: Session, sub_id: str, decision: str, reason: str) -> None:
    _require(session, CAN_DECIDE, "record underwriting decisions")
    sub = _sub(sub_id)
    decision = decision.upper()
    if decision not in ("QUOTE", "DECLINE", "REFER"):
        raise ActionError("Decision must be quote, decline or refer.")
    if sub["status"] == "decided":
        raise ActionError("This submission already has a decision. Decisions cannot be changed.")
    if sub["status"] in ("inbox", "processing") or not sub.get("risk"):
        raise ActionError("The file is not prepared yet. Run triage first.")
    if len(reason.strip()) < 20:
        raise ActionError("Give a reason of at least a sentence. It goes on the regulatory record.")

    tiv = appetite.total_tiv(sub["extracted"] or {})
    authority = session.acting.authority_usd
    rec = sub["risk"]["recommendation"]
    hard = (sub.get("appetite") or {}).get("hard_outcome")
    outstanding = [m["item"] for m in (sub.get("completeness") or {}).get("missing", []) if m["severity"] == "required"]

    if decision == "QUOTE" and tiv > authority:
        raise ActionError(f"Total insured value ${tiv:,.0f} is above your authority (${authority:,.0f}). Refer it.")
    if decision == "QUOTE" and hard == "REFER" and session.role != "senior_underwriter":
        raise ActionError("The appetite guide requires a referral for this file. Refer it to a senior underwriter.")
    if sub["status"] == "referred" and session.role != "senior_underwriter" and decision != "REFER":
        raise ActionError("This file was referred. Only a senior underwriter can decide it.")

    payload = {
        "decision": decision, "reason": reason.strip(), "agent_recommendation": rec,
        "agent_confidence": sub["risk"].get("confidence"), "agrees_with_agent": rec == decision,
        "appetite_rule_outcome": hard, "total_tiv": tiv, "decider_authority_usd": authority,
        "outstanding_items_at_decision": outstanding,
        "appetite_guide_version": appetite.load_guide()["version"],
    }
    ts = db.now_iso()
    if decision == "REFER":
        if session.role == "senior_underwriter":
            raise ActionError("Senior underwriters decide referred files: quote or decline.")
        db.update_submission(sub_id, status="referred", assigned_to="tom.reyes@tarnfield.example")
        audit.record(sub_id, session.actor_label, session.role, "referral_recorded",
                     {**payload, "referred_to": "tom.reyes@tarnfield.example"})
        return
    fields = {"status": "decided", "decision": decision, "decided_by": session.actor_label, "decided_at": ts,
              "decision_reason": reason.strip()}
    if not sub.get("first_response_at"):
        fields["first_response_at"] = ts
    db.update_submission(sub_id, **fields)
    audit.record(sub_id, session.actor_label, session.role, "decision_recorded", payload)


def push_to_policy_system(session: Session, sub_id: str) -> dict[str, Any]:
    _require(session, CAN_WORK, "update the policy system")
    sub = _sub(sub_id)
    if sub["status"] != "decided":
        raise ActionError("Only decided submissions go to the policy system.")
    if policy_system.records_for(sub_id):
        raise ActionError("Already sent to the policy system.")
    record = policy_system.push_record(sub, session.actor_label)
    audit.record(sub_id, session.actor_label, session.role, "policy_system_updated", record)
    return record


# ---- queue and dashboard ----------------------------------------------------

STATUS_ORDER = {"ready": 0, "referred": 1, "needs_info": 2, "processing": 3, "inbox": 4, "failed": 5, "decided": 6}


def queue_sort_key(sub: dict[str, Any]):
    return (STATUS_ORDER.get(sub["status"], 9), sub["received_at"])


def _hours(a: str | None, b: str | None) -> float | None:
    if not a or not b:
        return None
    return (datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds() / 3600


def dashboard() -> dict[str, Any]:
    subs = db.list_submissions()
    s = get_settings()
    status = Counter(x["status"] for x in subs)
    recs = Counter((x.get("risk") or {}).get("recommendation") for x in subs if x.get("risk"))
    decided = [x for x in subs if x["status"] == "decided" and x.get("risk")]
    agree = [x for x in decided if x["decision"] == x["risk"]["recommendation"]]
    overrides = [x for x in decided if x["decision"] != x["risk"]["recommendation"]]
    rule_hits: Counter = Counter()
    for x in subs:
        for f in (x.get("appetite") or {}).get("findings", []):
            if f["status"] == "FAIL" and f["outcome"] in ("DECLINE", "REFER"):
                rule_hits[f"{f['rule_id']} {f['title']}"] += 1
    response_hours = [h for h in (_hours(x["received_at"], x.get("first_response_at")) for x in subs) if h is not None]
    usage = db.query_one("SELECT COUNT(*) n, COALESCE(SUM(cost_usd),0) c, COALESCE(SUM(input_tokens),0) i,"
                         " COALESCE(SUM(output_tokens),0) o FROM llm_usage")
    referrals = [x for x in subs if x["status"] == "referred"]
    return {
        "total": len(subs), "status": dict(status), "recommendations": dict(recs),
        "decided": len(decided), "agreement_rate": (len(agree) / len(decided)) if decided else None,
        "overrides": overrides, "rule_hits": rule_hits.most_common(8),
        "median_first_response_h": statistics.median(response_hours) if response_hours else None,
        "responded": len(response_hours), "referrals": referrals,
        "spend_today": spend_today(), "daily_budget": s.daily_budget_usd,
        "llm_calls": usage["n"], "llm_cost_total": usage["c"], "tokens_in": usage["i"], "tokens_out": usage["o"],
        "model": s.model,
    }
