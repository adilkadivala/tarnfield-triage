"""Canned agent outputs for tests. Realistic enough to exercise every rule and screen."""

from __future__ import annotations

import copy


def harbor_point_extraction() -> dict:
    return {
        "insured_name": "Harbor Point Cold Storage LLC", "dba": None,
        "mailing_address": "400 Port Terminal Blvd, Elizabeth, NJ 07201", "primary_state": "NJ",
        "fein": "22-4819033", "naics_code": "493120",
        "business_description": "Refrigerated and frozen warehousing and regional distribution.",
        "years_in_business": 12, "annual_revenue_usd": 38_000_000, "employees": 85,
        "broker": {"agency_name": "Coastline Risk Partners", "contact_name": "Megan Doyle",
                   "email": "megan.doyle@coastlinerisk.example"},
        "requested_effective_date": "2027-02-01", "lines_requested": ["property", "general_liability"],
        "gl_limit_per_occurrence": 1_000_000, "gl_limit_aggregate": 2_000_000,
        "locations": [
            {"loc_no": 1, "address": "400 Port Terminal Blvd", "city": "Elizabeth", "state": "NJ", "county": "Union",
             "distance_to_coast_miles": 2.5, "occupancy": "Cold storage warehouse", "construction": "Non-combustible",
             "year_built": 2004, "stories": 1, "square_feet": 180000, "sprinklered": "full", "protection_class": 2,
             "building_value": 9_500_000, "contents_value": 6_200_000, "business_income_value": 1_400_000,
             "tiv": 17_100_000, "roof_updated_year": 2019, "electrical_updated_year": 2004},
            {"loc_no": 2, "address": "75 Industrial Way", "city": "Edison", "state": "NJ", "county": "Middlesex",
             "distance_to_coast_miles": 9.0, "occupancy": "Office and dry warehouse",
             "construction": "Masonry non-combustible", "year_built": 1998, "stories": 1, "square_feet": 40000,
             "sprinklered": "full", "protection_class": 3, "building_value": 2_100_000, "contents_value": 800_000,
             "business_income_value": 400_000, "tiv": 3_300_000, "roof_updated_year": 2016,
             "electrical_updated_year": 2011},
        ],
        "loss_history": {"carrier": "Keystone Mutual Insurance Company", "years_covered": 5,
                         "valued_as_of": "2026-12-01", "total_incurred": 186_400, "total_premium": 1_132_000,
                         "loss_ratio": 0.165, "claims": [
                             {"date": "2023-07-03", "line": "property", "description": "Ammonia compressor failure; spoilage",
                              "incurred": 142_000, "status": "closed"}]},
        "documents": [
            {"filename": "harbor_application.pdf", "doc_type": "application", "summary": "Application."},
            {"filename": "harbor_statement_of_values.xlsx", "doc_type": "schedule_of_values", "summary": "SOV."},
            {"filename": "harbor_loss_runs.pdf", "doc_type": "loss_runs", "summary": "Loss runs."},
            {"filename": "covering_email.txt", "doc_type": "covering_note", "summary": "Broker cover note."},
        ],
        "conflicts": [],
        "provenance": [{"field": "insured_name", "document": "harbor_application.pdf", "evidence": "Named insured"}],
        "extraction_notes": [],
    }


def appetite_ok() -> dict:
    return {"findings": [
        {"rule_id": "CLASS-02", "status": "PASS", "evidence": "Cold storage warehousing", "reasoning": "Target class."},
        {"rule_id": "PROP-04", "status": "PASS", "evidence": "Loc 1 ESFR", "reasoning": "Fully sprinklered."},
        {"rule_id": "LOSS-03", "status": "PASS", "evidence": "Largest loss $142,000", "reasoning": "Below $250k."},
        {"rule_id": "MADE-UP-9", "status": "FAIL", "evidence": "x", "reasoning": "Invented rule."},
    ], "overall_note": "In appetite."}


def risk(rec: str = "QUOTE", cites=("CLASS-02",)) -> dict:
    return {
        "summary": "Well-protected cold storage operator with a modest loss record.",
        "key_exposures": ["Ammonia refrigeration"], "strengths": ["ESFR sprinklers"], "concerns": ["Spoilage"],
        "loss_analysis": "One spoilage loss in five years.", "recommendation": rec, "confidence": "high",
        "reasons": [{"reason": "Target class, sprinklered.", "cites": list(cites)}],
        "suggested_conditions": ["Refrigeration maintenance contract"],
        "questions_for_underwriter": ["Is spoilage cover wanted?"],
    }


def broker_request() -> dict:
    return {"subject": "Missing items", "body": "Hi Megan,\n\nPlease send...\n\nTarnfield Underwriting",
            "internal_note": "Ask for loss runs first."}


def responses(extraction: dict | None = None, rec: str = "QUOTE") -> dict:
    return {
        "intake": copy.deepcopy(extraction or harbor_point_extraction()),
        "appetite": appetite_ok(),
        "risk": risk(rec),
        "broker_request": broker_request(),
    }
