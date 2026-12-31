export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(method: string, url: string, body?: unknown): Promise<T> {
  const init: RequestInit = { method, credentials: "same-origin", headers: {} }
  if (body instanceof FormData) init.body = body
  else if (body !== undefined) {
    init.body = JSON.stringify(body)
    ;(init.headers as Record<string, string>)["Content-Type"] = "application/json"
  }
  const r = await fetch(url, init)
  if (!r.ok) {
    let msg = r.statusText
    try {
      const j = await r.json()
      msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail)
    } catch {
      /* not JSON */
    }
    throw new ApiError(r.status, msg)
  }
  return r.json() as Promise<T>
}

export const api = {
  get: <T>(url: string) => request<T>("GET", url),
  post: <T>(url: string, body?: unknown) => request<T>("POST", url, body ?? {}),
}

// ---- types (mirror app/main.py) ----------------------------------------------

export type Role = "assistant" | "underwriter" | "senior_underwriter" | "cuo" | "compliance" | "reviewer"
export interface User { email: string; name: string; role: Role; title: string; authority_usd: number }
export interface Me {
  login: User; acting: User; is_reviewer: boolean; can_work: boolean; can_decide: boolean
  personas: User[]; spend_today: number; daily_budget: number; runs_left: number; model: string; llm_enabled: boolean
}

export type Status = "inbox" | "processing" | "needs_info" | "ready" | "referred" | "decided" | "failed"
export type Rec = "QUOTE" | "DECLINE" | "REFER"
export type Outcome = "DECLINE" | "REFER" | "INFO" | "PASS"

export interface SubSummary {
  id: string; subject: string; insured_name: string | null; status: Status; received_at: string
  broker_email: string; source: string; broker_agency: string | null; business_description: string | null
  tiv: number | null; recommendation: Rec | null; confidence: "low" | "medium" | "high" | null
  blocking_rules: { rule_id: string; outcome: Outcome }[]
  decision: Rec | null; decided_by: string | null; decided_at: string | null; decision_reason: string | null
  files: string[]; missing_required: number | null; first_response_at: string | null
}

export interface Location {
  loc_no: number; address: string | null; city: string | null; state: string | null; county: string | null
  distance_to_coast_miles: number | null; occupancy: string | null; construction: string | null
  year_built: number | null; stories: number | null; square_feet: number | null
  sprinklered: "full" | "partial" | "none" | "unknown"; protection_class: number | null
  building_value: number | null; contents_value: number | null; business_income_value: number | null
  tiv: number | null; roof_updated_year: number | null; electrical_updated_year: number | null
}
export interface Extracted {
  insured_name: string | null; dba: string | null; mailing_address: string | null; primary_state: string | null
  fein: string | null; naics_code: string | null; business_description: string | null
  years_in_business: number | null; annual_revenue_usd: number | null; employees: number | null
  broker: { agency_name: string | null; contact_name: string | null; email: string | null }
  requested_effective_date: string | null; lines_requested: string[]
  gl_limit_per_occurrence: number | null; gl_limit_aggregate: number | null
  locations: Location[]
  loss_history: {
    carrier: string | null; years_covered: number | null; valued_as_of: string | null
    total_incurred: number | null; total_premium: number | null; loss_ratio: number | null
    claims: { date: string | null; line: string | null; description: string; incurred: number | null; status: string }[]
  }
  documents: { filename: string; doc_type: string; summary: string }[]
  conflicts: { field: string; values: { source: string; value: string }[]; note: string }[]
  provenance: { field: string; document: string; evidence: string }[]
  extraction_notes: string[]
}
export interface Finding {
  rule_id: string; title: string; outcome: Outcome; status: "PASS" | "FAIL" | "UNKNOWN" | "NOT_APPLICABLE"
  evidence: string; reasoning: string; check: "code" | "judgement"
}
export interface Risk {
  summary: string; key_exposures: string[]; strengths: string[]; concerns: string[]; loss_analysis: string
  recommendation: Rec; confidence: "low" | "medium" | "high"
  reasons: { reason: string; cites: string[]; unverified_cites?: string[] }[]
  suggested_conditions: string[]; questions_for_underwriter: string[]; guardrail_flags: string[]; total_tiv: number
}
export interface AgentRun {
  agent: string; model_served: string; model_requested?: string; prompt_version?: string
  input_tokens: number; output_tokens: number; cost_usd: number; latency_ms: number
  fallback_used: boolean; stop_reason?: string; ts: string; precomputed: boolean; effort?: string
}
export interface SubDetail extends SubSummary {
  email_body: string | null
  files_meta: { filename: string; sha256: string; size: number; media_type: string }[]
  extracted: Extracted | null
  completeness: { complete: boolean; missing: { item: string; field: string; severity: "required" | "clarify" }[]; required_count: number; clarify_count: number } | null
  pas: { match: string | null; account_id?: string; name?: string; existing_insured?: boolean; history?: { date: string; type: string; outcome: string; underwriter: string; note: string }[] } | null
  appetite: { findings: Finding[]; hard_outcome: string; overall_note?: string; dropped_findings?: unknown[] } | null
  risk: Risk | null
  broker_request: { subject: string; body: string; internal_note: string } | null
  error: string | null; run_progress: string | null
  outbox: { id: number; to_addr: string; subject: string; body: string; ts: string; sent_by: string }[]
  agent_runs: AgentRun[]; policy_records: { id: number; ts: string; pushed_by: string; record: Record<string, any> }[]
  guide_version: string; assigned_to: string | null
}

export interface AuditEvent {
  seq: number; ts: string; submission_id: string | null; actor: string; actor_role: string
  event_type: string; payload: Record<string, any>; prev_hash: string; hash: string
}
export interface Chain { ok: boolean; events_checked: number; head?: string; broken_at_seq?: number }

// ---- formatting ---------------------------------------------------------------

export function money(v: number | null | undefined, compact = true): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—"
  if (compact && Math.abs(v) >= 1_000_000) return `$${(v / 1_000_000).toFixed(2)}M`
  if (compact && Math.abs(v) >= 10_000) return `$${Math.round(v / 1000)}K`
  return `$${Math.round(v).toLocaleString("en-US")}`
}

export function num(v: number | null | undefined): string {
  if (v === null || v === undefined) return "—"
  return Number.isInteger(v) ? v.toLocaleString("en-US") : v.toLocaleString("en-US", { maximumFractionDigits: 2 })
}

export function ago(ts: string | null | undefined): string {
  if (!ts) return "—"
  const s = (Date.now() - new Date(ts).getTime()) / 1000
  if (s < 60) return "just now"
  if (s < 3600) return `${Math.floor(s / 60)}m ago`
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`
  return `${Math.floor(s / 86400)}d ago`
}

export function dateTime(ts: string | null | undefined): string {
  if (!ts) return "—"
  return new Date(ts).toLocaleString("en-US", { month: "short", day: "numeric", year: "numeric", hour: "2-digit", minute: "2-digit" })
}

export function shortEmail(e: string | null | undefined): string {
  if (!e) return "—"
  return e.replace("@tarnfield.example", "")
}

export const STATUS_LABEL: Record<Status, string> = {
  inbox: "New", processing: "Agents working", needs_info: "Needs info", ready: "Ready to decide",
  referred: "Referred", decided: "Decided", failed: "Failed",
}

export const ROLE_LABEL: Record<Role, string> = {
  assistant: "Assistant", underwriter: "Underwriter", senior_underwriter: "Senior underwriter",
  cuo: "CUO", compliance: "Compliance", reviewer: "Reviewer",
}
