"""Appetite guide stand-in: loads the versioned YAML guide and runs the rules that can be checked by code.

Rules that need judgement are sent to the appetite agent, which must cite a rule id that exists here.
"""

from __future__ import annotations

import hashlib
from datetime import date
from functools import lru_cache
from typing import Any

import yaml

from app.config import DATA_DIR

GUIDE_PATH = DATA_DIR / "appetite_guide.yaml"

TIER1_WIND_STATES = {"FL", "TX", "LA", "MS", "AL", "SC", "NC"}
PROHIBITED_KEYWORDS = [
    "firework", "pyrotechnic", "explosive", "cannabis", "marijuana", "dispensary", "firearm",
    "ammunition", "crypto", "bitcoin mining", "demolition", "amusement park", "waste-to-energy",
    "chemical manufactur",
]
PROHIBITED_NAICS_PREFIXES = ("32592", "332992", "332993", "332994", "238910", "713110")


@lru_cache
def load_guide() -> dict[str, Any]:
    raw = GUIDE_PATH.read_bytes()
    guide = yaml.safe_load(raw)
    guide["sha256"] = hashlib.sha256(raw).hexdigest()[:16]
    return guide


def rules_by_id() -> dict[str, dict[str, Any]]:
    out = {}
    for section in load_guide()["sections"]:
        for r in section["rules"]:
            out[r["id"]] = {**r, "section": section["title"]}
    return out


def guide_text(judgement_only: bool = False) -> str:
    """Plain-text rendering of the guide for the agent prompt."""
    g = load_guide()
    lines = [f"APPETITE GUIDE version {g['version']} (effective {g['effective']})",
             f"Licensed states: {', '.join(g['licensed_states'])}", ""]
    for section in g["sections"]:
        lines.append(f"## {section['title']}")
        for r in section["rules"]:
            if judgement_only and r["check"] != "judgement":
                continue
            lines.append(f"[{r['id']}] {r['title']} (outcome if breached: {r['outcome']}) - {r['text'].strip()}")
        lines.append("")
    return "\n".join(lines)


def _finding(rule_id: str, status: str, evidence: str) -> dict[str, Any]:
    r = rules_by_id()[rule_id]
    return {"rule_id": rule_id, "title": r["title"], "outcome": r["outcome"], "status": status,
            "evidence": evidence, "reasoning": "Checked by code against the extracted data.", "check": "code"}


def _money(v: float | None) -> str:
    return "unknown" if v is None else f"${v:,.0f}"


def total_tiv(sub: dict[str, Any]) -> float:
    return sum((loc.get("tiv") or 0) for loc in sub.get("locations", []))


def code_checks(sub: dict[str, Any], received: date | None = None) -> list[dict[str, Any]]:
    g = load_guide()
    received = received or date.today()
    out: list[dict[str, Any]] = []
    locs = sub.get("locations") or []

    # ELIG-01 licensed states
    states = [loc.get("state") for loc in locs]
    if not states or any(s is None for s in states):
        out.append(_finding("ELIG-01", "UNKNOWN", "One or more locations have no state."))
    else:
        bad = sorted({s for s in states if s.upper() not in g["licensed_states"]})
        out.append(_finding("ELIG-01", "FAIL" if bad else "PASS",
                            f"Unlicensed: {', '.join(bad)}" if bad else f"States: {', '.join(sorted(set(states)))}"))

    # ELIG-02 revenue band
    rev = sub.get("annual_revenue_usd")
    if rev is None:
        out.append(_finding("ELIG-02", "UNKNOWN", "Annual revenue not provided."))
    else:
        ok = 2_000_000 <= rev <= 250_000_000
        out.append(_finding("ELIG-02", "PASS" if ok else "FAIL", f"Annual revenue {_money(rev)}"))

    # ELIG-03 years in business
    yrs = sub.get("years_in_business")
    if yrs is None:
        out.append(_finding("ELIG-03", "UNKNOWN", "Years in business not provided."))
    else:
        out.append(_finding("ELIG-03", "PASS" if yrs >= 3 else "FAIL", f"{yrs} years in business"))

    # CLASS-01 prohibited classes
    text = " ".join(filter(None, [sub.get("business_description"), sub.get("insured_name"),
                                  *[loc.get("occupancy") for loc in locs]])).lower()
    naics = (sub.get("naics_code") or "").strip()
    hits = [k for k in PROHIBITED_KEYWORDS if k in text]
    naics_hit = naics.startswith(PROHIBITED_NAICS_PREFIXES) if naics else False
    if hits or naics_hit:
        ev = []
        if hits:
            ev.append(f"description mentions: {', '.join(hits)}")
        if naics_hit:
            ev.append(f"NAICS {naics} is a prohibited code")
        out.append(_finding("CLASS-01", "FAIL", "; ".join(ev)))
    else:
        out.append(_finding("CLASS-01", "PASS", f"No prohibited class found (NAICS {naics or 'unknown'})."))

    # PROP-01 coastal frame
    p01_status, p01_ev = "NOT_APPLICABLE", "No location in a Tier 1 wind state."
    for loc in locs:
        st = (loc.get("state") or "").upper()
        if st not in TIER1_WIND_STATES:
            continue
        cons = (loc.get("construction") or "").lower()
        dist = loc.get("distance_to_coast_miles")
        combustible = "frame" in cons or "joisted" in cons
        if dist is None or not cons:
            p01_status, p01_ev = "UNKNOWN", f"Location {loc['loc_no']} in {st}: construction or distance to coast missing."
        elif combustible and dist <= 1:
            p01_status, p01_ev = "FAIL", f"Location {loc['loc_no']} in {st}: {loc.get('construction')}, {dist} mi from coast."
            break
        elif p01_status != "UNKNOWN":
            p01_status, p01_ev = "PASS", f"Location {loc['loc_no']} in {st}: {loc.get('construction')}, {dist} mi from coast."
    out.append(_finding("PROP-01", p01_status, p01_ev))

    # PROP-02 single location value
    big = [loc for loc in locs if (loc.get("tiv") or 0) > 30_000_000]
    out.append(_finding("PROP-02", "FAIL" if big else "PASS",
                        "; ".join(f"Location {loc['loc_no']} TIV {_money(loc.get('tiv'))}" for loc in big)
                        or f"Largest location TIV {_money(max((loc.get('tiv') or 0) for loc in locs) if locs else None)}"))

    # PROP-05 protection class
    pcs = [(loc["loc_no"], loc.get("protection_class")) for loc in locs]
    poor = [f"Location {n}: PC {pc}" for n, pc in pcs if pc is not None and pc >= 9]
    unknown_pc = [n for n, pc in pcs if pc is None]
    if poor:
        out.append(_finding("PROP-05", "FAIL", "; ".join(poor)))
    elif unknown_pc:
        out.append(_finding("PROP-05", "UNKNOWN", f"Protection class missing for location(s) {unknown_pc}"))
    else:
        out.append(_finding("PROP-05", "PASS", ", ".join(f"Loc {n}: PC {pc}" for n, pc in pcs)))

    # LOSS-01 loss runs present, five years, valued within 90 days
    lh = sub.get("loss_history") or {}
    yrs_cov = lh.get("years_covered")
    valued = lh.get("valued_as_of")
    if not yrs_cov:
        out.append(_finding("LOSS-01", "FAIL", "No loss runs in the submission."))
    else:
        age = None
        try:
            age = (received - date.fromisoformat(valued[:10])).days if valued else None
        except ValueError:
            age = None
        problems = []
        if yrs_cov < 5:
            problems.append(f"only {yrs_cov} years covered")
        if age is None:
            problems.append("valuation date unknown")
        elif age > 90:
            problems.append(f"valued {age} days before receipt")
        out.append(_finding("LOSS-01", "FAIL" if problems else "PASS",
                            "; ".join(problems) if problems else f"{yrs_cov} years, valued {valued}"))

    # LOSS-02 loss ratio
    lr = lh.get("loss_ratio")
    if lr is None and lh.get("total_incurred") is not None and lh.get("total_premium"):
        lr = lh["total_incurred"] / lh["total_premium"]
    if lr is None:
        out.append(_finding("LOSS-02", "UNKNOWN", "Loss ratio cannot be computed."))
    else:
        out.append(_finding("LOSS-02", "FAIL" if lr > 0.60 else "PASS", f"Five-year loss ratio {lr:.0%}"))

    # GL-02 limits
    if "general_liability" in (sub.get("lines_requested") or []):
        occ, agg = sub.get("gl_limit_per_occurrence"), sub.get("gl_limit_aggregate")
        if occ is None:
            out.append(_finding("GL-02", "UNKNOWN", "Requested GL limits not stated."))
        else:
            over = occ > 2_000_000 or (agg or 0) > 4_000_000
            out.append(_finding("GL-02", "FAIL" if over else "PASS", f"Requested {_money(occ)} / {_money(agg)}"))
    else:
        out.append(_finding("GL-02", "NOT_APPLICABLE", "GL not requested."))

    return out


def hard_outcome(findings: list[dict[str, Any]]) -> str:
    """The strongest outcome among failed rules: DECLINE > REFER > PASS."""
    fails = {f["outcome"] for f in findings if f["status"] == "FAIL"}
    if "DECLINE" in fails:
        return "DECLINE"
    if "REFER" in fails:
        return "REFER"
    return "PASS"
