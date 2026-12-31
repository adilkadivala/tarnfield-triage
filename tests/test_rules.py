from datetime import date

from app import appetite, completeness
from tests.fakes import harbor_point_extraction


def by_id(findings):
    return {f["rule_id"]: f for f in findings}


def test_clean_submission_passes_code_rules():
    f = by_id(appetite.code_checks(harbor_point_extraction(), date(2026, 12, 28)))
    assert all(x["status"] in ("PASS", "NOT_APPLICABLE") for x in f.values()), f
    assert appetite.hard_outcome(list(f.values())) == "PASS"


def test_prohibited_class_by_keyword_and_naics():
    sub = harbor_point_extraction()
    sub["business_description"] = "Manufacture of consumer fireworks"
    sub["naics_code"] = "325920"
    f = by_id(appetite.code_checks(sub))
    assert f["CLASS-01"]["status"] == "FAIL"
    assert appetite.hard_outcome(list(f.values())) == "DECLINE"


def test_coastal_frame_declines_and_missing_distance_is_unknown():
    sub = harbor_point_extraction()
    sub["locations"] = [sub["locations"][0] | {"state": "TX", "construction": "Frame", "distance_to_coast_miles": 0.2}]
    assert by_id(appetite.code_checks(sub))["PROP-01"]["status"] == "FAIL"
    sub["locations"][0]["distance_to_coast_miles"] = None
    assert by_id(appetite.code_checks(sub))["PROP-01"]["status"] == "UNKNOWN"


def test_unlicensed_state_large_location_and_loss_ratio():
    sub = harbor_point_extraction()
    sub["locations"][0]["state"] = "FL"
    sub["locations"][0]["tiv"] = 34_000_000
    sub["loss_history"]["loss_ratio"] = 0.72
    f = by_id(appetite.code_checks(sub))
    assert f["ELIG-01"]["status"] == "FAIL"
    assert f["PROP-02"]["status"] == "FAIL"
    assert f["LOSS-02"]["status"] == "FAIL"


def test_stale_or_missing_loss_runs():
    sub = harbor_point_extraction()
    f = by_id(appetite.code_checks(sub, date(2027, 6, 1)))
    assert f["LOSS-01"]["status"] == "FAIL" and "days" in f["LOSS-01"]["evidence"]
    sub["loss_history"] = {"carrier": None, "years_covered": None, "valued_as_of": None, "total_incurred": None,
                           "total_premium": None, "loss_ratio": None, "claims": []}
    f = by_id(appetite.code_checks(sub))
    assert f["LOSS-01"]["status"] == "FAIL"
    assert f["LOSS-02"]["status"] == "UNKNOWN"


def test_every_rule_id_in_guide_is_unique_and_typed():
    rules = appetite.rules_by_id()
    assert len(rules) >= 15
    assert all(r["check"] in ("code", "judgement") for r in rules.values())
    assert all(r["outcome"] in ("DECLINE", "REFER", "PASS", "INFO") for r in rules.values())


def test_completeness_flags_missing_fields_loss_runs_and_conflicts():
    assert completeness.check(harbor_point_extraction())["complete"]
    sub = harbor_point_extraction()
    sub["fein"] = None
    sub["locations"][0]["sprinklered"] = "unknown"
    sub["locations"][0]["year_built"] = 1962
    sub["locations"][0]["roof_updated_year"] = None
    sub["loss_history"]["years_covered"] = None
    sub["conflicts"] = [{"field": "total TIV", "values": [{"source": "application", "value": "$9.1M"},
                                                         {"source": "SOV", "value": "$12.6M"}], "note": ""}]
    c = completeness.check(sub)
    items = " | ".join(m["item"] for m in c["missing"])
    assert "FEIN" in items and "sprinkler" in items and "roof" in items and "loss runs" in items
    assert c["clarify_count"] == 1
    assert not c["complete"]
