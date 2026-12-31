import pytest

from app import audit, db, llm
from app.agents.graph import run_triage
from tests import fakes


def test_seed_loads_inbox_with_file_hashes(seeded):
    subs = db.list_submissions()
    assert len(subs) == 7
    assert all(s["status"] == "inbox" for s in subs)
    hub = db.get_submission("SUB-24101")
    assert {f["filename"] for f in hub["files"]} == {
        "harbor_application.pdf", "harbor_statement_of_values.xlsx", "harbor_loss_runs.pdf"}
    assert all(len(f["sha256"]) == 64 for f in hub["files"])
    assert audit.events_for("SUB-24101")[0]["event_type"] == "email_received"


def test_full_pipeline_prepares_file_but_never_decides(seeded, fake_llm):
    run_triage("SUB-24101", "priya.shah@tarnfield.example", "assistant")
    sub = db.get_submission("SUB-24101")
    assert sub["status"] == "ready"
    assert sub["decision"] is None and sub["decided_by"] is None
    assert sub["risk"]["recommendation"] == "QUOTE"
    # agents called in order; broker request skipped because nothing is missing
    assert [c["agent"] for c in fake_llm.calls] == ["intake", "appetite", "risk"]
    # intake got the PDF as a native document block and the spreadsheet as text
    blocks = fake_llm.calls[0]["content"]
    assert any(b["type"] == "document" and b["title"] == "harbor_application.pdf" for b in blocks)
    assert any("harbor_statement_of_values.xlsx" in b.get("text", "") for b in blocks)
    types = [e["event_type"] for e in audit.events_for("SUB-24101")]
    assert types.count("agent_output") == 3
    assert types[-1] == "triage_completed"
    agent_ev = [e for e in audit.events_for("SUB-24101") if e["event_type"] == "agent_output"]
    assert all(e["payload"]["meta"]["prompt_version"] and e["payload"]["meta"]["model_served"] for e in agent_ev)
    assert audit.verify_chain()["ok"]


def test_citation_guard_drops_invented_rules_and_fills_unassessed(seeded, fake_llm):
    run_triage("SUB-24101", "priya.shah@tarnfield.example", "assistant")
    ap = db.get_submission("SUB-24101")["appetite"]
    ids = {f["rule_id"] for f in ap["findings"]}
    assert "MADE-UP-9" not in ids
    assert ap["dropped_findings"][0]["rule_id"] == "MADE-UP-9"
    assert next(f for f in ap["findings"] if f["rule_id"] == "CLASS-03")["status"] == "UNKNOWN"


def test_guardrail_flags_quote_against_decline_rule(seeded):
    ext = fakes.harbor_point_extraction()
    ext["business_description"] = "Fireworks storage"
    llm.set_llm(llm.FakeLLM(fakes.responses(ext, rec="QUOTE")))
    run_triage("SUB-24101", "priya.shah@tarnfield.example", "assistant")
    risk = db.get_submission("SUB-24101")["risk"]
    assert risk["recommendation"] == "QUOTE"  # the agent's view is kept, not silently rewritten
    assert any("DECLINE rule failed" in f for f in risk["guardrail_flags"])


def test_missing_info_drafts_broker_request(seeded):
    ext = fakes.harbor_point_extraction()
    ext["fein"] = None
    backend = llm.FakeLLM(fakes.responses(ext))
    llm.set_llm(backend)
    run_triage("SUB-24101", "priya.shah@tarnfield.example", "assistant")
    sub = db.get_submission("SUB-24101")
    assert sub["status"] == "needs_info"
    assert sub["broker_request"]["to"] == "megan.doyle@coastlinerisk.example"
    assert "FEIN" in backend.calls[-1]["content"][0]["text"]


def test_reassess_skips_intake(seeded, fake_llm):
    run_triage("SUB-24101", "a", "assistant")
    fake_llm.calls.clear()
    run_triage("SUB-24101", "a", "assistant", reassess=True)
    assert [c["agent"] for c in fake_llm.calls] == ["appetite", "risk"]


def test_failure_is_recorded(seeded):
    def boom(_):
        raise RuntimeError("model unavailable")
    llm.set_llm(llm.FakeLLM({**fakes.responses(), "intake": boom}))
    with pytest.raises(RuntimeError):
        run_triage("SUB-24101", "a", "assistant")
    sub = db.get_submission("SUB-24101")
    assert sub["status"] == "failed" and "model unavailable" in sub["error"]
    assert audit.events_for("SUB-24101")[-1]["event_type"] == "triage_failed"


def test_daily_budget_blocks_agent_calls(seeded, fake_llm, monkeypatch):
    monkeypatch.setenv("DAILY_BUDGET_USD", "0.02")
    from app import config
    config.get_settings.cache_clear()
    run_triage("SUB-24101", "a", "assistant")  # three calls of $0.008; the third starts under the cap
    with pytest.raises(llm.BudgetExceeded):
        run_triage("SUB-24102", "a", "assistant", reassess=False)
