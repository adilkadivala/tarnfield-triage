import { useQuery } from "@tanstack/react-query"
import { Link } from "react-router-dom"

import { PageHeader } from "@/components/app-shell"
import { RecBadge, StatusBadge } from "@/components/badges"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { api, shortEmail, STATUS_LABEL, type Status, type SubSummary } from "@/lib/api"

interface Dash {
  total: number; status: Record<string, number>; recommendations: Record<string, number>; decided: number
  agreement_rate: number | null; overrides: (SubSummary & { agent: string })[]; rule_hits: { rule: string; count: number }[]
  median_first_response_h: number | null; responded: number; referrals: SubSummary[]
  spend_today: number; daily_budget: number; llm_calls: number; llm_cost_total: number; tokens_in: number; tokens_out: number; model: string
}

function Stat({ label, value, hint }: { label: string; value: React.ReactNode; hint?: string }) {
  return (
    <Card size="sm">
      <CardContent>
        <div className="text-xs text-muted-foreground">{label}</div>
        <div className="mt-1 text-2xl font-semibold tabular">{value}</div>
        {hint && <div className="mt-0.5 text-xs text-muted-foreground">{hint}</div>}
      </CardContent>
    </Card>
  )
}

const STATUS_BAR: Record<string, string> = {
  inbox: "bg-slate-300", processing: "bg-sky-400", needs_info: "bg-amber-400", ready: "bg-emerald-500",
  referred: "bg-violet-500", decided: "bg-slate-600", failed: "bg-red-500",
}

export default function Dashboard() {
  const { data: d } = useQuery({ queryKey: ["dashboard"], queryFn: () => api.get<Dash>("/api/dashboard") })
  if (!d) return <Skeleton className="h-96 w-full" />
  const maxHit = Math.max(1, ...d.rule_hits.map((r) => r.count))
  const order: Status[] = ["inbox", "processing", "needs_info", "ready", "referred", "decided", "failed"]
  const recTotal = Object.values(d.recommendations).reduce((a, b) => a + b, 0) || 1

  return (
    <>
      <PageHeader title="Underwriting dashboard" description="Flow, agent quality and spend across every submission in the system." />
      <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Submissions" value={d.total} hint={`${d.decided} decided`} />
        <Stat
          label="Median first response"
          value={d.median_first_response_h == null ? "—" : d.median_first_response_h < 24 ? `${d.median_first_response_h.toFixed(1)}h` : `${(d.median_first_response_h / 24).toFixed(1)}d`}
          hint={`Across ${d.responded} files · baseline 3 working days`}
        />
        <Stat label="Underwriter agreed with agent" value={d.agreement_rate == null ? "—" : `${Math.round(d.agreement_rate * 100)}%`} hint={`${d.overrides.length} overrides`} />
        <Stat label="Agent spend" value={`$${d.llm_cost_total.toFixed(2)}`} hint={`${d.llm_calls} calls · today $${d.spend_today.toFixed(2)} of $${d.daily_budget}`} />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle className="text-base">Pipeline</CardTitle><CardDescription>Where files are now.</CardDescription></CardHeader>
          <CardContent className="space-y-4">
            <div className="flex h-3 overflow-hidden rounded-full bg-muted">
              {order.filter((s) => d.status[s]).map((s) => (
                <div key={s} className={STATUS_BAR[s]} style={{ width: `${(d.status[s] / d.total) * 100}%` }} title={`${STATUS_LABEL[s]}: ${d.status[s]}`} />
              ))}
            </div>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {order.filter((s) => d.status[s]).map((s) => (
                <div key={s} className="flex items-center justify-between rounded-md border px-3 py-2 text-sm">
                  <StatusBadge status={s} /><span className="font-semibold tabular">{d.status[s]}</span>
                </div>
              ))}
            </div>
            <div>
              <div className="mb-2 text-xs text-muted-foreground">Agent recommendations</div>
              <div className="flex gap-2">
                {(["QUOTE", "REFER", "DECLINE"] as const).map((r) => (
                  <div key={r} className="flex-1 rounded-md border px-3 py-2">
                    <RecBadge rec={r} />
                    <div className="mt-1 text-lg font-semibold tabular">{d.recommendations[r] ?? 0}</div>
                    <div className="text-xs text-muted-foreground">{Math.round(((d.recommendations[r] ?? 0) / recTotal) * 100)}%</div>
                  </div>
                ))}
              </div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle className="text-base">Rules that fire most</CardTitle><CardDescription>Breached DECLINE and REFER rules across all files.</CardDescription></CardHeader>
          <CardContent className="space-y-2.5">
            {d.rule_hits.length === 0 && <p className="text-sm text-muted-foreground">No breaches yet.</p>}
            {d.rule_hits.map((r) => (
              <div key={r.rule} className="space-y-1">
                <div className="flex justify-between text-sm"><span><span className="font-mono text-xs font-semibold">{r.rule.split(" ")[0]}</span> {r.rule.split(" ").slice(1).join(" ")}</span><span className="tabular">{r.count}</span></div>
                <div className="h-1.5 rounded-full bg-muted"><div className="h-full rounded-full bg-primary/70" style={{ width: `${(r.count / maxHit) * 100}%` }} /></div>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle className="text-base">Overrides</CardTitle><CardDescription>Where the underwriter decided differently from the agent. Worth reading.</CardDescription></CardHeader>
          <CardContent>
            {d.overrides.length === 0 ? <p className="text-sm text-muted-foreground">None yet.</p> : (
              <ul className="divide-y">
                {d.overrides.map((o) => (
                  <li key={o.id} className="py-3 text-sm">
                    <Link to={`/submissions/${o.id}`} className="font-medium hover:underline">{o.insured_name}</Link>
                    <div className="mt-1 flex items-center gap-2 text-xs text-muted-foreground">
                      Agent <RecBadge rec={o.agent as any} /> → {shortEmail(o.decided_by)} <RecBadge rec={o.decision} />
                    </div>
                    <p className="mt-1 text-muted-foreground">“{o.decision_reason}”</p>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle className="text-base">Open referrals</CardTitle><CardDescription>Waiting on a senior underwriter.</CardDescription></CardHeader>
          <CardContent>
            {d.referrals.length === 0 ? <p className="text-sm text-muted-foreground">None.</p> : (
              <ul className="divide-y">
                {d.referrals.map((r) => (
                  <li key={r.id} className="flex items-center justify-between py-3 text-sm">
                    <Link to={`/submissions/${r.id}`} className="font-medium hover:underline">{r.insured_name}</Link>
                    <span className="text-xs text-muted-foreground">{r.id}</span>
                  </li>
                ))}
              </ul>
            )}
            <p className="mt-4 text-xs text-muted-foreground">Model {d.model} · {d.tokens_in.toLocaleString()} input / {d.tokens_out.toLocaleString()} output tokens to date.</p>
          </CardContent>
        </Card>
      </div>
    </>
  )
}
