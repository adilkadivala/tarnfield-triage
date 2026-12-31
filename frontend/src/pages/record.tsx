import { useQuery } from "@tanstack/react-query"
import { Download, Printer } from "lucide-react"
import { Navigate, useParams } from "react-router-dom"

import { Button, buttonVariants } from "@/components/ui/button"
import { ApiError, api, dateTime, type AuditEvent, type Chain } from "@/lib/api"

interface DecisionRecord {
  record_type: string; generated_at: string; submission_id: string; insured_name: string; received_at: string; status: string
  inputs: { filename: string; sha256: string; size: number }[]; agent_recommendation: string | null
  human_decision: { decision: string | null; decided_by: string | null; decided_at: string | null; reason: string | null }
  events: AuditEvent[]; chain_verification: Chain
}

function Field({ k, v }: { k: string; v: React.ReactNode }) {
  return <div className="grid grid-cols-[180px_1fr] gap-4 py-1.5 text-sm"><dt className="text-muted-foreground">{k}</dt><dd>{v ?? "—"}</dd></div>
}

/** Printable decision record: plain, dense, no app chrome. */
export default function RecordPage() {
  const { id } = useParams()
  const { data: r, error } = useQuery({ queryKey: ["record", id], queryFn: () => api.get<DecisionRecord>(`/api/submissions/${id}/record`) })
  if (error instanceof ApiError && error.status === 401) return <Navigate to="/login" replace />
  if (!r) return null
  const outputs = r.events.filter((e) => e.event_type === "agent_output")
  const people = r.events.filter((e) => ["human_edit", "broker_request_sent", "decision_recorded", "referral_recorded"].includes(e.event_type))

  return (
    <div className="mx-auto max-w-3xl bg-white px-10 py-10 text-[13px] print:px-0 print:py-0">
      <div className="no-print mb-6 flex justify-end gap-2">
        <a className={buttonVariants({ variant: "outline", size: "sm" })} href={`/api/submissions/${r.submission_id}/record.json`}><Download /> JSON</a>
        <Button size="sm" onClick={() => window.print()}><Printer /> Print / PDF</Button>
      </div>
      <header className="mb-6 border-b pb-4">
        <div className="text-xs tracking-wide text-muted-foreground uppercase">Tarnfield Commercial Insurance · Submission decision record</div>
        <h1 className="mt-1 text-2xl font-semibold">{r.insured_name}</h1>
        <div className="mt-1 font-mono text-xs text-muted-foreground">{r.submission_id} · {r.record_type} · generated {dateTime(r.generated_at)}</div>
      </header>

      <section className="mb-6">
        <h2 className="mb-2 font-semibold">Decision</h2>
        <dl>
          <Field k="Agent recommendation" v={r.agent_recommendation} />
          <Field k="Human decision" v={<span className="font-semibold">{r.human_decision.decision ?? (r.status === "referred" ? "REFER (pending senior decision)" : "Not yet decided")}</span>} />
          <Field k="Decided by" v={r.human_decision.decided_by} />
          <Field k="Decided at" v={dateTime(r.human_decision.decided_at)} />
          <Field k="Reason" v={r.human_decision.reason} />
          <Field k="Agrees with agent" v={r.human_decision.decision ? (r.human_decision.decision === r.agent_recommendation ? "Yes" : "No (override)") : "—"} />
        </dl>
      </section>

      <section className="mb-6">
        <h2 className="mb-2 font-semibold">Information used</h2>
        <table className="w-full text-left text-xs">
          <thead><tr className="border-b text-muted-foreground"><th className="py-1.5">File</th><th>Size</th><th>SHA-256</th></tr></thead>
          <tbody>
            {r.inputs.map((f) => (
              <tr key={f.filename} className="border-b"><td className="py-1.5">{f.filename}</td><td>{(f.size / 1024).toFixed(0)} KB</td><td className="font-mono break-all">{f.sha256}</td></tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="mb-6">
        <h2 className="mb-2 font-semibold">Agent outputs</h2>
        <table className="w-full text-left text-xs">
          <thead><tr className="border-b text-muted-foreground"><th className="py-1.5">Agent</th><th>Model</th><th>Prompt</th><th>Tokens</th><th>Event</th></tr></thead>
          <tbody>
            {outputs.map((e) => (
              <tr key={e.seq} className="border-b">
                <td className="py-1.5">{e.payload.meta?.agent}</td><td>{e.payload.meta?.model_served}</td><td>{e.payload.meta?.prompt_version}</td>
                <td>{e.payload.meta?.input_tokens} / {e.payload.meta?.output_tokens}</td><td className="font-mono">#{e.seq}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="mb-6">
        <h2 className="mb-2 font-semibold">Human actions</h2>
        {people.length === 0 ? <p className="text-muted-foreground">None.</p> : (
          <ul className="space-y-2">
            {people.map((e) => (
              <li key={e.seq} className="border-l-2 pl-3">
                <div className="font-medium">{e.event_type.replaceAll("_", " ")} · {e.actor}</div>
                <div className="text-xs text-muted-foreground">#{e.seq} · {dateTime(e.ts)}</div>
                {e.payload.reason && <div>“{e.payload.reason}”</div>}
                {e.payload.note && <div>Source: {e.payload.note}</div>}
                {e.payload.changes && e.payload.changes.map((c: any) => <div key={c.field} className="font-mono text-xs">{c.field}: {String(c.before)} → {String(c.after)}</div>)}
                {e.payload.subject && <div>“{e.payload.subject}” to {e.payload.to}</div>}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section>
        <h2 className="mb-2 font-semibold">Integrity</h2>
        <p>
          {r.events.length} events for this submission. Full chain {r.chain_verification.ok ? "verified" : `BROKEN at #${r.chain_verification.broken_at_seq}`} across{" "}
          {r.chain_verification.events_checked} events{r.chain_verification.head && <>; head <span className="font-mono text-xs break-all">{r.chain_verification.head}</span></>}.
        </p>
      </section>
    </div>
  )
}
