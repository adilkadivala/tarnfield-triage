import pytest

from app import audit, db, llm, service
from app.agents.graph import run_triage
from tests import fakes
from tests.conftest import session_for

PRIYA = "priya.shah@tarnfield.example"
MARCUS = "marcus.bell@tarnfield.example"   # authority $10M
ELENA = "elena.ortiz@tarnfield.example"    # authority $25M
TOM = "tom.reyes@tarnfield.example"        # senior
GRACE = "grace.kim@tarnfield.example"      # compliance
REASON = "Target class, full sprinklers, 17% loss ratio. Quote at expiring terms."


@pytest.fixture
def ready(seeded, fake_llm):
    run_triage("SUB-24101", PRIYA, "assistant")   # TIV $20.4M
    return "SUB-24101"


def test_only_underwriters_decide(ready):
    for who in (PRIYA, GRACE, "ruth.adeyemi@tarnfield.example"):
        with pytest.raises(service.ActionError, match="cannot record"):
            service.record_decision(session_for(who), ready, "QUOTE", REASON)


def test_authority_limit_blocks_quote_but_allows_decline_and_refer(ready):
    with pytest.raises(service.ActionError, match="above your authority"):
        service.record_decision(session_for(MARCUS), ready, "QUOTE", REASON)
    service.record_decision(session_for(MARCUS), ready, "REFER", "Above my authority; please review the ammonia exposure.")
    sub = db.get_submission(ready)
    assert sub["status"] == "referred" and sub["decision"] is None
    with pytest.raises(service.ActionError, match="Only a senior underwriter"):
        service.record_decision(session_for(ELENA), ready, "QUOTE", REASON)
    service.record_decision(session_for(TOM), ready, "QUOTE", REASON)
    sub = db.get_submission(ready)
    assert sub["status"] == "decided" and sub["decided_by"] == TOM


def test_reason_required_and_decision_is_final(ready):
    with pytest.raises(service.ActionError, match="reason"):
        service.record_decision(session_for(ELENA), ready, "QUOTE", "ok")
    service.record_decision(session_for(ELENA), ready, "QUOTE", REASON)
    with pytest.raises(service.ActionError, match="cannot be changed"):
        service.record_decision(session_for(ELENA), ready, "DECLINE", "Changed my mind about the whole thing.")
    ev = [e for e in audit.events_for(ready) if e["event_type"] == "decision_recorded"][-1]
    assert ev["payload"]["agrees_with_agent"] is True
    assert ev["payload"]["agent_recommendation"] == "QUOTE"
    assert ev["actor"] == ELENA


def test_override_is_recorded(ready):
    service.record_decision(session_for(ELENA), ready, "DECLINE", "Ammonia system age concerns me; decline for now.")
    ev = audit.events_for(ready)[-1]
    assert ev["payload"]["agrees_with_agent"] is False
    assert service.dashboard()["overrides"][0]["id"] == ready


def test_refer_rule_forces_referral(seeded):
    ext = fakes.harbor_point_extraction()
    ext["loss_history"]["loss_ratio"] = 0.8
    llm.set_llm(llm.FakeLLM(fakes.responses(ext, rec="REFER")))
    run_triage("SUB-24101", PRIYA, "assistant")
    with pytest.raises(service.ActionError, match="requires a referral"):
        service.record_decision(session_for(ELENA), "SUB-24101", "QUOTE", REASON)


def test_cannot_decide_before_triage(seeded):
    with pytest.raises(service.ActionError, match="not prepared"):
        service.record_decision(session_for(ELENA), "SUB-24102", "QUOTE", REASON)


def test_human_edit_is_logged_with_before_after_and_source(ready):
    changes = service.edit_fields(session_for(PRIYA), ready, {"top.fein": "22-0000000", "loc.1.tiv": "18,000,000"},
                                  "Broker email 12/30")
    assert {c["field"] for c in changes} == {"fein", "locations[1].tiv"}
    ev = audit.events_for(ready)[-1]
    assert ev["event_type"] == "human_edit" and ev["payload"]["note"] == "Broker email 12/30"
    assert db.get_submission(ready)["extracted"]["locations"][0]["tiv"] == 18_000_000
    with pytest.raises(service.ActionError, match="where the corrected value"):
        service.edit_fields(session_for(PRIYA), ready, {"top.fein": "1"}, "")


def test_broker_request_goes_to_outbox_and_sets_first_response(ready):
    service.send_broker_request(session_for(PRIYA), ready, "b@x.example", "Missing", "Please send loss runs.")
    sub = db.get_submission(ready)
    assert sub["first_response_at"] is not None
    assert db.query_one("SELECT COUNT(*) n FROM outbox")["n"] == 1


def test_policy_system_push_only_after_decision(ready):
    with pytest.raises(service.ActionError, match="Only decided"):
        service.push_to_policy_system(session_for(PRIYA), ready)
    service.record_decision(session_for(ELENA), ready, "QUOTE", REASON)
    rec = service.push_to_policy_system(session_for(PRIYA), ready)
    assert rec["transaction"] == "new_business_quote"
    with pytest.raises(service.ActionError, match="Already"):
        service.push_to_policy_system(session_for(PRIYA), ready)


def test_user_run_quota(seeded, fake_llm):
    s = session_for(PRIYA)
    for sid in ("SUB-24101", "SUB-24102", "SUB-24103"):
        service.start_triage(s, sid, background=False)
    with pytest.raises(service.ActionError, match="live agent runs"):
        service.start_triage(s, "SUB-24104", background=False)


def test_export_record_contains_inputs_agents_and_decision(ready):
    service.record_decision(session_for(ELENA), ready, "QUOTE", REASON)
    rec = audit.export_record(ready)
    assert rec["human_decision"]["decided_by"] == ELENA
    assert rec["agent_recommendation"] == "QUOTE"
    assert len(rec["inputs"]) == 3 and rec["chain_verification"]["ok"]
    assert {e["event_type"] for e in rec["events"]} >= {"email_received", "agent_output", "decision_recorded"}


def test_rerun_keeps_referral_and_broker_email_keeps_decision(ready):
    service.record_decision(session_for(MARCUS), ready, "REFER", "Above my authority; please review the ammonia exposure.")
    run_triage(ready, PRIYA, "assistant", reassess=True)
    assert db.get_submission(ready)["status"] == "referred"
    service.record_decision(session_for(TOM), ready, "QUOTE", REASON)
    service.send_broker_request(session_for(PRIYA), ready, "b@x.example", "Quote", "Quote attached.")
    assert db.get_submission(ready)["status"] == "decided"
