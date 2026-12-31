"""Structured outputs for every agent.

Every field is required (nullable where the data may be absent) so the JSON schema sent to Claude
has no optional parameters, and a missing value is an explicit `null` we can show to a person.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

DocType = Literal["application", "schedule_of_values", "loss_runs", "covering_note", "other"]
Sprinklers = Literal["full", "partial", "none", "unknown"]


class Broker(BaseModel):
    agency_name: str | None
    contact_name: str | None
    email: str | None


class Location(BaseModel):
    loc_no: int
    address: str | None
    city: str | None
    state: str | None = Field(description="Two-letter US state code")
    county: str | None
    distance_to_coast_miles: float | None
    occupancy: str | None
    construction: str | None = Field(description="e.g. frame, joisted masonry, non-combustible, masonry non-combustible, fire resistive")
    year_built: int | None
    stories: int | None
    square_feet: int | None
    sprinklered: Sprinklers
    protection_class: int | None
    building_value: float | None
    contents_value: float | None
    business_income_value: float | None
    tiv: float | None = Field(description="Total insured value for this location in USD")
    roof_updated_year: int | None
    electrical_updated_year: int | None


class Claim(BaseModel):
    date: str | None
    line: str | None = Field(description="property or general_liability")
    description: str
    incurred: float | None
    status: Literal["open", "closed", "unknown"]


class LossHistory(BaseModel):
    carrier: str | None
    years_covered: int | None
    valued_as_of: str | None = Field(description="Date the loss runs were valued, ISO format if possible")
    total_incurred: float | None
    total_premium: float | None
    loss_ratio: float | None = Field(description="Incurred / premium as a fraction, e.g. 0.42")
    claims: list[Claim]


class DocumentClass(BaseModel):
    filename: str
    doc_type: DocType
    summary: str


class ConflictValue(BaseModel):
    source: str
    value: str


class Conflict(BaseModel):
    field: str
    values: list[ConflictValue]
    note: str


class Provenance(BaseModel):
    field: str
    document: str
    evidence: str = Field(description="Short verbatim snippet or cell reference supporting the value")


class Submission(BaseModel):
    insured_name: str | None
    dba: str | None
    mailing_address: str | None
    primary_state: str | None
    fein: str | None
    naics_code: str | None
    business_description: str | None
    years_in_business: int | None
    annual_revenue_usd: float | None
    employees: int | None
    broker: Broker
    requested_effective_date: str | None
    lines_requested: list[Literal["property", "general_liability"]]
    gl_limit_per_occurrence: float | None
    gl_limit_aggregate: float | None
    locations: list[Location]
    loss_history: LossHistory
    documents: list[DocumentClass]
    conflicts: list[Conflict] = Field(description="Values that disagree between documents")
    provenance: list[Provenance] = Field(description="Where key values came from")
    extraction_notes: list[str]


class BrokerRequest(BaseModel):
    subject: str
    body: str
    internal_note: str = Field(description="One or two sentences for the underwriting assistant")


FindingStatus = Literal["PASS", "FAIL", "UNKNOWN", "NOT_APPLICABLE"]


class AppetiteFinding(BaseModel):
    rule_id: str
    status: FindingStatus
    evidence: str = Field(description="Facts from the submission the finding rests on")
    reasoning: str


class AppetiteAssessment(BaseModel):
    findings: list[AppetiteFinding]
    overall_note: str


class Reason(BaseModel):
    reason: str
    cites: list[str] = Field(description="Appetite rule ids (e.g. PROP-04) or document filenames")


class RiskAssessment(BaseModel):
    summary: str = Field(description="Four to six sentences an underwriter reads first")
    key_exposures: list[str]
    strengths: list[str]
    concerns: list[str]
    loss_analysis: str
    recommendation: Literal["QUOTE", "DECLINE", "REFER"]
    confidence: Literal["low", "medium", "high"]
    reasons: list[Reason]
    suggested_conditions: list[str] = Field(description="Subjectivities or conditions if quoted")
    questions_for_underwriter: list[str]
