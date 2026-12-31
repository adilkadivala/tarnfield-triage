"""Deterministic completeness check: what an underwriter needs before deciding.

The completeness agent only drafts the broker email; the list of missing items comes from here so it
is the same every time and can be tested.
"""

from __future__ import annotations

from typing import Any

from app.appetite import code_checks

REQUIRED_TOP = [
    ("insured_name", "Named insured"),
    ("mailing_address", "Mailing address"),
    ("fein", "FEIN"),
    ("naics_code", "NAICS code or class of business"),
    ("business_description", "Description of operations"),
    ("years_in_business", "Years in business"),
    ("annual_revenue_usd", "Annual revenue"),
    ("requested_effective_date", "Requested effective date"),
]

REQUIRED_LOCATION = [
    ("address", "street address"),
    ("construction", "construction type"),
    ("year_built", "year built"),
    ("sprinklered", "sprinkler status"),
    ("protection_class", "public protection class"),
    ("tiv", "total insured value"),
]


def check(sub: dict[str, Any]) -> dict[str, Any]:
    missing: list[dict[str, str]] = []
    for key, label in REQUIRED_TOP:
        if sub.get(key) in (None, "", []):
            missing.append({"item": label, "field": key, "severity": "required"})

    lines = sub.get("lines_requested") or []
    if "general_liability" in lines and sub.get("gl_limit_per_occurrence") is None:
        missing.append({"item": "Requested GL limits", "field": "gl_limit_per_occurrence", "severity": "required"})

    locs = sub.get("locations") or []
    if "property" in lines and not locs:
        missing.append({"item": "Schedule of locations and values", "field": "locations", "severity": "required"})
    for loc in locs:
        for key, label in REQUIRED_LOCATION:
            v = loc.get(key)
            if v in (None, "") or (key == "sprinklered" and v == "unknown"):
                missing.append({"item": f"Location {loc.get('loc_no')}: {label}",
                                "field": f"locations[{loc.get('loc_no')}].{key}", "severity": "required"})
        if (loc.get("year_built") or 9999) < 1970 and not loc.get("roof_updated_year"):
            missing.append({"item": f"Location {loc.get('loc_no')}: roof, electrical, plumbing and HVAC update years",
                            "field": f"locations[{loc.get('loc_no')}].roof_updated_year", "severity": "required"})

    loss01 = next(f for f in code_checks(sub) if f["rule_id"] == "LOSS-01")
    if loss01["status"] == "FAIL":
        missing.append({"item": f"Five years of currently valued loss runs ({loss01['evidence']})",
                        "field": "loss_history", "severity": "required"})

    for c in sub.get("conflicts") or []:
        vals = "; ".join(f"{v['source']}: {v['value']}" for v in c.get("values", []))
        missing.append({"item": f"Confirm {c['field']} - documents disagree ({vals})",
                        "field": c["field"], "severity": "clarify"})

    required = [m for m in missing if m["severity"] == "required"]
    return {
        "complete": not missing,
        "missing": missing,
        "required_count": len(required),
        "clarify_count": len(missing) - len(required),
    }
