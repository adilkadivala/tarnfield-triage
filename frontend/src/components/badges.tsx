import { cn } from "@/lib/utils"
import { STATUS_LABEL, type Finding, type Outcome, type Rec, type Status } from "@/lib/api"

const pill = "inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs font-medium ring-1 ring-inset whitespace-nowrap"

const STATUS_STYLE: Record<Status, string> = {
  inbox: "bg-slate-50 text-slate-700 ring-slate-200",
  processing: "bg-sky-50 text-sky-700 ring-sky-200",
  needs_info: "bg-amber-50 text-amber-800 ring-amber-200",
  ready: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  referred: "bg-violet-50 text-violet-700 ring-violet-200",
  decided: "bg-slate-100 text-slate-700 ring-slate-200",
  failed: "bg-red-50 text-red-700 ring-red-200",
}

export function StatusBadge({ status }: { status: Status }) {
  return (
    <span className={cn(pill, STATUS_STYLE[status])}>
      {status === "processing" && <span className="size-1.5 animate-pulse rounded-full bg-sky-500" />}
      {STATUS_LABEL[status] ?? status}
    </span>
  )
}

const REC_STYLE: Record<Rec, string> = {
  QUOTE: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  DECLINE: "bg-red-50 text-red-700 ring-red-200",
  REFER: "bg-amber-50 text-amber-800 ring-amber-200",
}

export function RecBadge({ rec, size = "sm" }: { rec: Rec | null | undefined; size?: "sm" | "lg" }) {
  if (!rec) return <span className="text-muted-foreground">—</span>
  return (
    <span className={cn(pill, REC_STYLE[rec], size === "lg" && "px-2.5 py-1 text-sm font-semibold")}>
      {rec.charAt(0) + rec.slice(1).toLowerCase()}
    </span>
  )
}

export function Confidence({ level }: { level: string | null | undefined }) {
  if (!level) return null
  const bars = level === "high" ? 3 : level === "medium" ? 2 : 1
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-muted-foreground">
      <span className="flex items-end gap-0.5">
        {[1, 2, 3].map((i) => (
          <span key={i} className={cn("w-1 rounded-sm", i <= bars ? "bg-foreground/60" : "bg-foreground/15")} style={{ height: 4 + i * 3 }} />
        ))}
      </span>
      {level} confidence
    </span>
  )
}

const OUTCOME_STYLE: Record<Outcome, string> = {
  DECLINE: "bg-red-50 text-red-700 ring-red-200",
  REFER: "bg-amber-50 text-amber-800 ring-amber-200",
  INFO: "bg-slate-50 text-slate-600 ring-slate-200",
  PASS: "bg-emerald-50 text-emerald-700 ring-emerald-200",
}

export function RuleChip({ id, outcome }: { id: string; outcome?: Outcome }) {
  return <span className={cn(pill, "font-mono text-[11px]", OUTCOME_STYLE[outcome ?? "INFO"])}>{id}</span>
}

export function OutcomeBadge({ outcome }: { outcome: Outcome }) {
  return <span className={cn(pill, OUTCOME_STYLE[outcome])}>{outcome === "PASS" ? "Target" : outcome.charAt(0) + outcome.slice(1).toLowerCase()}</span>
}

/** "Target class" rules (outcome PASS) are preferences, so failing one is "not preferred", not a breach. */
export function FindingResult({ f }: { f: Finding }) {
  if (f.outcome === "PASS") {
    const label = { PASS: "Preferred", FAIL: "Not preferred", UNKNOWN: "Unknown", NOT_APPLICABLE: "N/A" }[f.status]
    return <span className={cn(pill, f.status === "PASS" ? OUTCOME_STYLE.PASS : OUTCOME_STYLE.INFO)}>{label}</span>
  }
  const style = {
    FAIL: f.outcome === "DECLINE" ? OUTCOME_STYLE.DECLINE : f.outcome === "REFER" ? OUTCOME_STYLE.REFER : OUTCOME_STYLE.INFO,
    PASS: OUTCOME_STYLE.PASS,
    UNKNOWN: "bg-slate-50 text-slate-600 ring-slate-300 ring-dashed",
    NOT_APPLICABLE: "bg-transparent text-muted-foreground ring-transparent",
  }[f.status]
  const label = { FAIL: "Breached", PASS: "Met", UNKNOWN: "Unknown", NOT_APPLICABLE: "N/A" }[f.status]
  return <span className={cn(pill, style)}>{label}</span>
}

export function blocking(f: Finding) {
  return f.status === "FAIL" && (f.outcome === "DECLINE" || f.outcome === "REFER")
}
