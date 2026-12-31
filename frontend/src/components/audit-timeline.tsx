import {
  Bot, CheckCircle2, Cog, Download, FileInput, Gavel, Mail, Pencil, Play, Send, Server, TriangleAlert, Upload, type LucideIcon,
} from "lucide-react"
import { useState } from "react"
import { Link } from "react-router-dom"

import { Badge } from "@/components/ui/badge"
import { dateTime, type AuditEvent } from "@/lib/api"
import { cn } from "@/lib/utils"

const EVENT: Record<string, { icon: LucideIcon; label: string; tone?: string }> = {
  email_received: { icon: Mail, label: "Broker email received" },
  submission_uploaded: { icon: Upload, label: "Submission uploaded" },
  triage_started: { icon: Play, label: "Agents started" },
  agent_output: { icon: Bot, label: "Agent output", tone: "text-sky-600" },
  deterministic_checks: { icon: Cog, label: "Rule checks run by code" },
  triage_completed: { icon: CheckCircle2, label: "Triage completed", tone: "text-emerald-600" },
  triage_failed: { icon: TriangleAlert, label: "Triage failed", tone: "text-red-600" },
  human_edit: { icon: Pencil, label: "Data corrected by a person", tone: "text-amber-600" },
  broker_request_sent: { icon: Send, label: "Broker request sent" },
  decision_recorded: { icon: Gavel, label: "Decision recorded", tone: "text-primary" },
  referral_recorded: { icon: Gavel, label: "Referred to senior underwriter", tone: "text-violet-600" },
  policy_system_updated: { icon: Server, label: "Pushed to policy system" },
  record_exported: { icon: Download, label: "Decision record exported" },
}

function summary(e: AuditEvent): React.ReactNode {
  const p = e.payload
  switch (e.event_type) {
    case "agent_output": {
      const m = p.meta ?? {}
      return (
        <>
          <span className="font-medium">{m.agent}</span> · {m.model_served} · prompt {m.prompt_version} · {m.input_tokens?.toLocaleString()} in /{" "}
          {m.output_tokens?.toLocaleString()} out · ${m.cost_usd?.toFixed(3)}
          {p.precomputed && <Badge variant="outline" className="ml-2">precomputed</Badge>}
        </>
      )
    }
    case "decision_recorded":
      return (
        <>
          <span className="font-medium">{p.decision}</span>
          {p.agrees_with_agent === false && <Badge variant="destructive" className="ml-2">overrides agent ({p.agent_recommendation})</Badge>}
          {p.reason && <span className="mt-1 block text-muted-foreground">“{p.reason}”</span>}
        </>
      )
    case "human_edit":
      return (
        <>
          {(p.changes ?? []).map((c: any) => (
            <span key={c.field} className="block">
              <code className="text-xs">{c.field}</code>: {String(c.before ?? "—")} → <span className="font-medium">{String(c.after ?? "—")}</span>
            </span>
          ))}
          <span className="block text-muted-foreground">Source: {p.note}</span>
        </>
      )
    case "broker_request_sent":
      return <>To {p.to} · “{p.subject}”</>
    case "triage_completed":
      return <>Status {p.status} · agent recommends {p.agent_recommendation ?? "—"} ({p.confidence}) · {p.note}</>
    case "deterministic_checks":
      return <>{(p.code_findings ?? []).length} code checks against guide v{p.appetite_guide_version} · {p.completeness?.required_count ?? 0} required items missing</>
    case "email_received":
    case "submission_uploaded":
      return <>{(p.files ?? []).length} files hashed (SHA-256)</>
    case "triage_failed":
      return <span className="text-red-600">{p.error}</span>
    case "referral_recorded":
      return <>Referred to {p.referred_to}{p.reason && <span className="mt-1 block text-muted-foreground">“{p.reason}”</span>}</>
    default:
      return null
  }
}

export function AuditTimeline({ events, showSubmission = false }: { events: AuditEvent[]; showSubmission?: boolean }) {
  const [open, setOpen] = useState<number | null>(null)
  return (
    <ol className="relative space-y-0">
      {events.map((e, i) => {
        const meta = EVENT[e.event_type] ?? { icon: FileInput, label: e.event_type }
        const Icon = meta.icon
        return (
          <li key={e.seq} className="relative flex gap-4 pb-5">
            {i < events.length - 1 && <span className="absolute top-8 left-[15px] h-[calc(100%-2rem)] w-px bg-border" />}
            <span className={cn("z-10 grid size-8 shrink-0 place-items-center rounded-full border bg-card", meta.tone)}>
              <Icon className="size-4" />
            </span>
            <div className="min-w-0 flex-1 pt-1">
              <div className="flex flex-wrap items-baseline justify-between gap-x-4">
                <div className="text-sm font-medium">
                  {meta.label}
                  {showSubmission && e.submission_id && (
                    <Link to={`/submissions/${e.submission_id}`} className="ml-2 font-mono text-xs text-primary hover:underline">{e.submission_id}</Link>
                  )}
                </div>
                <div className="text-xs text-muted-foreground tabular">#{e.seq} · {dateTime(e.ts)}</div>
              </div>
              <div className="text-xs text-muted-foreground">{e.actor} <span className="opacity-70">({e.actor_role})</span></div>
              <div className="mt-1 text-sm">{summary(e)}</div>
              <button className="mt-1 text-xs text-muted-foreground hover:text-foreground" onClick={() => setOpen(open === e.seq ? null : e.seq)}>
                {open === e.seq ? "Hide" : "Show"} payload · hash {e.hash.slice(0, 12)}…
              </button>
              {open === e.seq && (
                <pre className="mt-2 max-h-80 overflow-auto rounded-md bg-muted p-3 text-[11px] leading-relaxed">
                  {JSON.stringify({ prev_hash: e.prev_hash, hash: e.hash, payload: e.payload }, null, 2)}
                </pre>
              )}
            </div>
          </li>
        )
      })}
    </ol>
  )
}
