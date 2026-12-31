"""The triage pipeline as a LangGraph state machine.

    START -> intake -> checks -> appetite -> risk -> (broker_request if anything is missing) -> finalize -> END
             ^ skipped when re-assessing after a person corrected the extracted data

Agents (Claude): intake, appetite, risk, broker_request.
Deterministic steps (code): checks (appetite code rules, completeness, policy-system lookup), finalize.
No node can record a decision. The pipeline ends at "ready for an underwriter".
Every node writes one audit event with its inputs' hashes, output, model and prompt version.
"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import date
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app import appetite, audit, completeness, db, policy_system
from app.agents import prompts
from app.agents.schemas import AppetiteAssessment, BrokerRequest, RiskAssessment, Submission
from app.documents import content_blocks
from app.llm import CallMeta, get_llm

log = logging.getLogger(__name__)


class TriageState(TypedDict, total=False):
    submission_id: str
    user_email: str
    user_role: str
    received_on: str
    files: list[dict[str, Any]]
    email_body: str | None
    reassess: bool
    prior_status: str
    extracted: dict[str, Any]
    code_findings: list[dict[str, Any]]
    completeness: dict[str, Any]
    pas: dict[str, Any]
    appetite: dict[str, Any]
    risk: dict[str, Any]
    broker_request: dict[str, Any] | None


def _progress(state: TriageState, step: str) -> None:
    db.update_submission(state["submission_id"], run_progress=step)


def _audit_agent(state: TriageState, meta: CallMeta, inputs: dict[str, Any], output: dict[str, Any]) -> None:
    audit.record(
        state["submission_id"], "agent:" + meta.agent, "agent", "agent_output",
        {"agent": meta.agent, "inputs": inputs, "output": output, "meta": meta.as_dict(),
         "appetite_guide_version": appetite.load_guide()["version"]},
    )


def _sha(obj: Any) -> str:
    return hashlib.sha256(audit.canonical(obj).encode()).hexdigest()[:16]


def _input_hashes(state: TriageState) -> list[dict[str, str]]:
    return [{"filename": f["filename"], "sha256": f["sha256"]} for f in state.get("files", [])]


# ---- nodes ---------------------------------------------------------------

def intake(state: TriageState) -> TriageState:
    _progress(state, "intake")
    blocks = content_blocks(state["files"], state.get("email_body"))
    blocks.append({"type": "text", "text": (
        f"Tarnfield submission id: {state['submission_id']}. Received {state['received_on']}.\n"
        "Extract the structured submission from the documents above.")})
    result, meta = get_llm().structured(
        agent="intake", prompt_version=prompts.INTAKE_VERSION, system=prompts.INTAKE_SYSTEM,
        content=blocks, schema=Submission, effort="medium", max_tokens=16000,
        user_email=state["user_email"], submission_id=state["submission_id"],
    )
    extracted = result.model_dump()
    _audit_agent(state, meta, {"files": _input_hashes(state), "email_body_chars": len(state.get("email_body") or "")},
                 extracted)
    db.update_submission(state["submission_id"], extracted_json=extracted,
                         insured_name=extracted.get("insured_name"))
    return {"extracted": extracted}


def checks(state: TriageState) -> TriageState:
    _progress(state, "checks")
    ext = state["extracted"]
    received = date.fromisoformat(state["received_on"][:10])
    findings = appetite.code_checks(ext, received)
    comp = completeness.check(ext)
    pas = policy_system.lookup(ext.get("insured_name"), ext.get("fein"))
    audit.record(state["submission_id"], "system:rules", "system", "deterministic_checks", {
        "appetite_guide_version": appetite.load_guide()["version"],
        "appetite_guide_sha256": appetite.load_guide()["sha256"],
        "code_findings": findings, "completeness": comp, "policy_system_lookup": pas,
    })
    db.update_submission(state["submission_id"], completeness_json=comp, pas_json=pas)
    return {"code_findings": findings, "completeness": comp, "pas": pas}


def appetite_node(state: TriageState) -> TriageState:
    _progress(state, "appetite")
    rules = appetite.rules_by_id()
    judgement_ids = [rid for rid, r in rules.items() if r["check"] == "judgement"]
    text = (
        f"{appetite.guide_text(judgement_only=True)}\n\n"
        f"JUDGEMENT RULES TO ASSESS: {', '.join(judgement_ids)}\n\n"
        f"CODE-CHECKED RESULTS (context only):\n{json.dumps(state['code_findings'], indent=1)}\n\n"
        f"POLICY SYSTEM HISTORY:\n{json.dumps(state['pas'], indent=1)}\n\n"
        f"SUBMISSION:\n{json.dumps(state['extracted'], indent=1)}"
    )
    result, meta = get_llm().structured(
        agent="appetite", prompt_version=prompts.APPETITE_VERSION, system=prompts.APPETITE_SYSTEM,
        content=[{"type": "text", "text": text}], schema=AppetiteAssessment, effort="medium", max_tokens=12000,
        user_email=state["user_email"], submission_id=state["submission_id"],
    )
    # Citation guard: keep only findings for real judgement rules; flag anything else.
    kept, dropped, seen = [], [], set()
    for f in result.findings:
        if f.rule_id in judgement_ids and f.rule_id not in seen:
            r = rules[f.rule_id]
            kept.append({**f.model_dump(), "title": r["title"], "outcome": r["outcome"], "check": "judgement"})
            seen.add(f.rule_id)
        else:
            dropped.append(f.model_dump())
    for rid in judgement_ids:
        if rid not in seen:
            r = rules[rid]
            kept.append({"rule_id": rid, "title": r["title"], "outcome": r["outcome"], "status": "UNKNOWN",
                         "evidence": "The agent did not assess this rule.", "reasoning": "", "check": "judgement"})
    all_findings = state["code_findings"] + kept
    out = {"findings": all_findings, "overall_note": result.overall_note, "dropped_findings": dropped,
           "hard_outcome": appetite.hard_outcome(all_findings)}
    _audit_agent(state, meta, {"submission_sha256": _sha(state["extracted"]), "judgement_rules": judgement_ids}, out)
    db.update_submission(state["submission_id"], appetite_json=out)
    return {"appetite": out}


def risk(state: TriageState) -> TriageState:
    _progress(state, "risk")
    text = (
        f"SUBMISSION:\n{json.dumps(state['extracted'], indent=1)}\n\n"
        f"APPETITE FINDINGS:\n{json.dumps(state['appetite']['findings'], indent=1)}\n\n"
        f"STRONGEST RULE OUTCOME: {state['appetite']['hard_outcome']}\n\n"
        f"COMPLETENESS:\n{json.dumps(state['completeness'], indent=1)}\n\n"
        f"POLICY SYSTEM HISTORY:\n{json.dumps(state['pas'], indent=1)}"
    )
    result, meta = get_llm().structured(
        agent="risk", prompt_version=prompts.RISK_VERSION, system=prompts.RISK_SYSTEM,
        content=[{"type": "text", "text": text}], schema=RiskAssessment, effort="high", max_tokens=16000,
        user_email=state["user_email"], submission_id=state["submission_id"],
    )
    out = result.model_dump()
    # Guardrails: flag (never silently change) a recommendation that contradicts the rules, and uncited reasons.
    valid_cites = set(appetite.rules_by_id()) | {f["filename"] for f in state.get("files", [])} | {"covering_email.txt"}
    flags = []
    hard = state["appetite"]["hard_outcome"]
    if hard == "DECLINE" and out["recommendation"] == "QUOTE":
        flags.append("Agent recommends QUOTE although a DECLINE rule failed. Review the appetite findings.")
    if hard == "REFER" and out["recommendation"] == "QUOTE":
        flags.append("Agent recommends QUOTE although a REFER rule failed. A referral is required by the guide.")
    for r in out["reasons"]:
        unknown = [c for c in r["cites"] if c not in valid_cites]
        r["unverified_cites"] = unknown
        if not r["cites"]:
            flags.append(f"Reason without a citation: {r['reason'][:80]}")
    out["guardrail_flags"] = flags
    out["total_tiv"] = appetite.total_tiv(state["extracted"])
    _audit_agent(state, meta, {"submission_sha256": _sha(state["extracted"]), "hard_outcome": hard,
                         "required_missing": state["completeness"]["required_count"]}, out)
    db.update_submission(state["submission_id"], risk_json=out)
    return {"risk": out}


def broker_request(state: TriageState) -> TriageState:
    _progress(state, "broker_request")
    ext = state["extracted"]
    text = (
        f"Submission id: {state['submission_id']}\nInsured: {ext.get('insured_name')}\n"
        f"Broker: {json.dumps(ext.get('broker'))}\n\nMISSING OR CONFLICTING ITEMS:\n"
        + "\n".join(f"- [{m['severity']}] {m['item']}" for m in state["completeness"]["missing"])
    )
    result, meta = get_llm().structured(
        agent="broker_request", prompt_version=prompts.BROKER_VERSION, system=prompts.BROKER_SYSTEM,
        content=[{"type": "text", "text": text}], schema=BrokerRequest, effort="low", max_tokens=4000,
        user_email=state["user_email"], submission_id=state["submission_id"],
    )
    out = {**result.model_dump(), "to": (ext.get("broker") or {}).get("email")}
    _audit_agent(state, meta, {"missing_items": state["completeness"]["missing"]}, out)
    db.update_submission(state["submission_id"], broker_request_json=out)
    return {"broker_request": out}


def finalize(state: TriageState) -> TriageState:
    comp = state["completeness"]
    if state.get("prior_status") == "referred":
        status = "referred"  # a re-run never undoes a referral; the senior underwriter still decides
    else:
        status = "needs_info" if comp["required_count"] > 0 else "ready"
    db.update_submission(state["submission_id"], status=status, run_progress="done", error=None)
    audit.record(state["submission_id"], "system:pipeline", "system", "triage_completed", {
        "status": status,
        "agent_recommendation": state["risk"]["recommendation"],
        "confidence": state["risk"]["confidence"],
        "note": "Recommendation only. Awaiting an underwriter's decision.",
    })
    return {}


# ---- wiring --------------------------------------------------------------

def _start(state: TriageState) -> str:
    return "checks" if state.get("reassess") else "intake"


def _after_risk(state: TriageState) -> str:
    return "broker_request" if state["completeness"]["missing"] else "finalize"


def build_graph():
    g = StateGraph(TriageState)
    g.add_node("intake", intake)
    g.add_node("checks", checks)
    g.add_node("appetite", appetite_node)
    g.add_node("risk", risk)
    g.add_node("broker_request", broker_request)
    g.add_node("finalize", finalize)
    g.add_conditional_edges(START, _start, {"intake": "intake", "checks": "checks"})
    g.add_edge("intake", "checks")
    g.add_edge("checks", "appetite")
    g.add_edge("appetite", "risk")
    g.add_conditional_edges("risk", _after_risk, {"broker_request": "broker_request", "finalize": "finalize"})
    g.add_edge("broker_request", "finalize")
    g.add_edge("finalize", END)
    return g.compile()


_graph = None


def run_triage(submission_id: str, user_email: str, user_role: str, reassess: bool = False) -> dict[str, Any]:
    global _graph
    if _graph is None:
        _graph = build_graph()
    sub = db.get_submission(submission_id)
    if sub is None:
        raise KeyError(submission_id)
    db.update_submission(submission_id, status="processing", run_progress="starting", error=None)
    audit.record(submission_id, user_email, user_role, "triage_started",
                 {"mode": "reassess" if reassess else "full", "model": _model_name()})
    state: TriageState = {
        "submission_id": submission_id, "user_email": user_email, "user_role": user_role,
        "received_on": sub["received_at"], "files": sub["files"], "email_body": sub["email_body"],
        "reassess": reassess, "prior_status": sub["status"],
    }
    if reassess:
        state["extracted"] = sub["extracted"]
    try:
        return _graph.invoke(state)
    except Exception as e:  # surface to the UI and the audit trail, never swallow
        log.exception("triage failed for %s", submission_id)
        db.update_submission(submission_id, status="failed", run_progress="failed", error=str(e)[:500])
        audit.record(submission_id, "system:pipeline", "system", "triage_failed", {"error": str(e)[:500]})
        raise


def _model_name() -> str:
    from app.config import get_settings
    return get_settings().model
