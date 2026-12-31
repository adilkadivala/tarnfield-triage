import { useQuery } from "@tanstack/react-query"
import { ExternalLink, FileSpreadsheet, FileText, History, ShieldAlert, TriangleAlert } from "lucide-react"
import { useEffect, useState } from "react"
import { Link, useLocation } from "react-router-dom"

import { AuditTimeline } from "@/components/audit-timeline"
import { blocking, FindingResult, OutcomeBadge, RecBadge, RuleChip } from "@/components/badges"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { api, dateTime, type AuditEvent, type Chain, type Finding, type SubDetail } from "@/lib/api"
import { cn } from "@/lib/utils"

const RULE_RE = /^[A-Z]+-\d+$/

function Cite({ cite, findings, unverified }: { cite: string; findings: Finding[]; unverified?: boolean }) {
  if (RULE_RE.test(cite)) {
    const f = findings.find((x) => x.rule_id === cite)
    return (
      <Link to={`?tab=appetite#${cite}`} replace className="hover:opacity-80" title={f ? `${f.title}: open in appetite check` : cite}>
        <RuleChip id={cite} outcome={f && blocking(f) ? f.outcome : f?.status === "PASS" ? "PASS" : "INFO"} />
      </Link>
    )
  }
  return (
    <span className={cn("inline-flex items-center gap-1 rounded-md bg-muted px-1.5 py-0.5 font-mono text-[11px] text-muted-foreground",
      unverified && "bg-red-50 text-red-700 ring-1 ring-red-200")}>
      <FileText className="size-3" />{cite}
    </span>
  )
}

function ListCard({ title, items, tone }: { title: string; items: string[]; tone?: string }) {
  return (
    <Card size="sm" className="gap-3">
      <CardHeader><CardTitle className={cn("text-sm", tone)}>{title}</CardTitle></CardHeader>
      <CardContent>
        {items.length === 0 ? <p className="text-sm text-muted-foreground">None noted.</p> : (
          <ul className="space-y-2 text-sm">
            {items.map((x) => <li key={x} className="flex gap-2"><span className="mt-2 size-1 shrink-0 rounded-full bg-foreground/40" />{x}</li>)}
          </ul>
        )}
      </CardContent>
    </Card>
  )
}

export function BriefTab({ sub }: { sub: SubDetail }) {
  const risk = sub.risk!
  const findings = sub.appetite?.findings ?? []
  const injection = (sub.extracted?.extraction_notes ?? []).filter((n) => /red flag|instruction/i.test(n) && !/no instructions/i.test(n))
  return (
    <div className="space-y-4">
      {injection.length > 0 && (
        <Alert variant="destructive">
          <ShieldAlert />
          <AlertTitle>Embedded instructions found in a broker document</AlertTitle>
          <AlertDescription>{injection.map((n) => <p key={n}>{n}</p>)}</AlertDescription>
        </Alert>
      )}
      {risk.guardrail_flags.length > 0 && (
        <Alert className="border-amber-300 bg-amber-50 text-amber-900">
          <TriangleAlert />
          <AlertTitle>Guardrail flags on the agent's output</AlertTitle>
          <AlertDescription className="text-amber-900">{risk.guardrail_flags.map((g) => <p key={g}>{g}</p>)}</AlertDescription>
        </Alert>
      )}
      <Card>
        <CardHeader>
          <div className="flex items-start justify-between gap-4">
            <div>
              <CardDescription className="text-xs font-medium tracking-wide uppercase">Agent brief</CardDescription>
              <CardTitle className="mt-1.5 flex items-center gap-3 text-lg">
                Recommends <RecBadge rec={risk.recommendation} size="lg" />
              </CardTitle>
            </div>
            <p className="max-w-[220px] text-right text-xs text-muted-foreground">Advisory only. Prepared by {sub.agent_runs.at(-1)?.model_served ?? "Claude"} agents.</p>
          </div>
        </CardHeader>
        <CardContent className="space-y-6">
          <p className="text-[15px] leading-relaxed">{risk.summary}</p>
          <div>
            <h3 className="mb-3 text-sm font-semibold">Why</h3>
            <ol className="space-y-3">
              {risk.reasons.map((r, i) => (
                <li key={i} className="flex gap-3 text-sm">
                  <span className="grid size-5 shrink-0 place-items-center rounded-full bg-muted text-[11px] font-medium tabular">{i + 1}</span>
                  <div className="space-y-1.5">
                    <p>{r.reason}</p>
                    <div className="flex flex-wrap gap-1">
                      {r.cites.map((c) => <Cite key={c} cite={c} findings={findings} unverified={r.unverified_cites?.includes(c)} />)}
                    </div>
                  </div>
                </li>
              ))}
            </ol>
          </div>
        </CardContent>
      </Card>
      <div className="grid gap-4 md:grid-cols-3">
        <ListCard title="Key exposures" items={risk.key_exposures} />
        <ListCard title="Strengths" items={risk.strengths} tone="text-emerald-700" />
        <ListCard title="Concerns" items={risk.concerns} tone="text-red-700" />
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <Card size="sm" className="gap-3">
          <CardHeader><CardTitle className="text-sm">Loss analysis</CardTitle></CardHeader>
          <CardContent className="text-sm leading-relaxed">{risk.loss_analysis}</CardContent>
        </Card>
        <Card size="sm" className="gap-3">
          <CardHeader><CardTitle className="flex items-center gap-2 text-sm"><History className="size-4" /> Policy system history</CardTitle></CardHeader>
          <CardContent className="text-sm">
            {!sub.pas?.match ? <p className="text-muted-foreground">No prior Tarnfield account found.</p> : (
              <div className="space-y-2">
                <p className="text-muted-foreground">
                  {sub.pas.account_id} · matched on {sub.pas.match}{sub.pas.existing_insured && <Badge variant="secondary" className="ml-2">Existing insured</Badge>}
                </p>
                {(sub.pas.history ?? []).map((h) => (
                  <div key={h.date + h.type} className="rounded-md border p-2.5">
                    <div className="flex justify-between text-xs text-muted-foreground"><span>{h.date} · {h.type}</span><span>{h.underwriter}</span></div>
                    <div className="font-medium">{h.outcome}</div>
                    <div className="text-xs text-muted-foreground">{h.note}</div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <ListCard title="Suggested conditions if quoted" items={risk.suggested_conditions} />
        <ListCard title="Questions for the underwriter" items={risk.questions_for_underwriter} />
      </div>
    </div>
  )
}

export function AppetiteTab({ sub }: { sub: SubDetail }) {
  const ap = sub.appetite!
  const breached = ap.findings.filter(blocking).length
  const { hash } = useLocation()
  const target = hash.slice(1)
  useEffect(() => {
    if (target) document.getElementById(`rule-${target}`)?.scrollIntoView({ behavior: "smooth", block: "center" })
  }, [target])
  return (
    <Card className="overflow-hidden p-0">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b px-5 py-4">
        <div>
          <h3 className="font-semibold">Appetite check</h3>
          <p className="text-sm text-muted-foreground">
            Code rules run on the extracted data. Judgement rules are assessed by the appetite agent, which must cite a real rule id.
          </p>
        </div>
        <div className="flex items-center gap-3 text-sm">
          <span className="text-muted-foreground">Guide v{sub.guide_version}</span>
          <span className="text-muted-foreground">{breached} breached</span>
          <span className="flex items-center gap-1.5">Strongest outcome <OutcomeBadge outcome={(ap.hard_outcome as any) === "PASS" ? "PASS" : (ap.hard_outcome as any)} /></span>
        </div>
      </div>
      <Table>
        <TableHeader>
          <TableRow className="bg-muted/40 hover:bg-muted/40">
            <TableHead className="w-[220px] pl-5">Rule</TableHead>
            <TableHead className="w-[110px]">Result</TableHead>
            <TableHead className="w-[90px]">If breached</TableHead>
            <TableHead>Evidence and reasoning</TableHead>
            <TableHead className="w-[90px] pr-5">Checked by</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {ap.findings.map((f) => (
            <TableRow key={f.rule_id} id={`rule-${f.rule_id}`}
              className={cn(blocking(f) && (f.outcome === "DECLINE" ? "bg-red-50/40" : "bg-amber-50/40"), target === f.rule_id && "bg-primary/5 ring-2 ring-primary/40 ring-inset")}>
              <TableCell className="pl-5 align-top whitespace-normal">
                <div className="font-mono text-xs font-semibold">{f.rule_id}</div>
                <div className="text-sm">{f.title}</div>
              </TableCell>
              <TableCell className="align-top"><FindingResult f={f} /></TableCell>
              <TableCell className="align-top"><OutcomeBadge outcome={f.outcome} /></TableCell>
              <TableCell className="align-top text-sm whitespace-normal">
                <p>{f.evidence}</p>
                {f.check === "judgement" && <p className="mt-1 text-xs text-muted-foreground">{f.reasoning}</p>}
              </TableCell>
              <TableCell className="pr-5 align-top">
                <Badge variant={f.check === "code" ? "secondary" : "outline"}>{f.check === "code" ? "Code" : "Agent"}</Badge>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {ap.overall_note && <p className="border-t px-5 py-3 text-sm text-muted-foreground">{ap.overall_note}</p>}
    </Card>
  )
}

export function DocumentsTab({ sub }: { sub: SubDetail }) {
  const [view, setView] = useState<string | null>(null)
  const { data: text } = useQuery({
    queryKey: ["file-text", sub.id, view],
    enabled: !!view,
    queryFn: async () => (await fetch(`/files/${sub.id}/${view}?view=1`)).text(),
  })
  const docClass = (f: string) => sub.extracted?.documents.find((d) => d.filename === f)
  return (
    <div className="space-y-4">
      <Card className="overflow-hidden p-0">
        <Table>
          <TableHeader>
            <TableRow className="bg-muted/40 hover:bg-muted/40">
              <TableHead className="pl-5">File</TableHead>
              <TableHead>Classified as</TableHead>
              <TableHead>Agent summary</TableHead>
              <TableHead className="pr-5 text-right">SHA-256</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {sub.files_meta.map((f) => {
              const sheet = /\.(xlsx|csv)$/i.test(f.filename)
              const d = docClass(f.filename)
              return (
                <TableRow key={f.filename}>
                  <TableCell className="pl-5 align-top">
                    <div className="flex items-center gap-2 font-medium">
                      {sheet ? <FileSpreadsheet className="size-4 text-emerald-600" /> : <FileText className="size-4 text-red-600" />}
                      {sheet ? (
                        <button className="hover:underline" onClick={() => setView(f.filename)}>{f.filename}</button>
                      ) : (
                        <a className="flex items-center gap-1 hover:underline" href={`/files/${sub.id}/${f.filename}`} target="_blank" rel="noreferrer">
                          {f.filename}<ExternalLink className="size-3 text-muted-foreground" />
                        </a>
                      )}
                    </div>
                    <div className="pl-6 text-xs text-muted-foreground">{(f.size / 1024).toFixed(0)} KB</div>
                  </TableCell>
                  <TableCell className="align-top">{d ? <Badge variant="secondary">{d.doc_type.replaceAll("_", " ")}</Badge> : "—"}</TableCell>
                  <TableCell className="max-w-[420px] align-top text-sm whitespace-normal text-muted-foreground">{d?.summary ?? "—"}</TableCell>
                  <TableCell className="pr-5 text-right align-top font-mono text-[11px] text-muted-foreground">{f.sha256.slice(0, 16)}…</TableCell>
                </TableRow>
              )
            })}
          </TableBody>
        </Table>
      </Card>
      {sub.email_body && (
        <Card size="sm">
          <CardHeader><CardTitle className="text-sm">Covering email</CardTitle><CardDescription>From {sub.broker_email} · {sub.subject}</CardDescription></CardHeader>
          <CardContent><pre className="font-sans text-sm whitespace-pre-wrap">{sub.email_body}</pre></CardContent>
        </Card>
      )}
      <Dialog open={!!view} onOpenChange={(o) => !o && setView(null)}>
        <DialogContent className="sm:max-w-4xl">
          <DialogHeader><DialogTitle>{view}</DialogTitle></DialogHeader>
          <p className="text-xs text-muted-foreground">Cell-referenced text, exactly as the intake agent received it.</p>
          <pre className="max-h-[60vh] overflow-auto rounded-md bg-muted p-4 text-xs leading-relaxed">{text ?? "Loading…"}</pre>
        </DialogContent>
      </Dialog>
    </div>
  )
}

export function RunsTab({ sub }: { sub: SubDetail }) {
  const { data } = useQuery({
    queryKey: ["audit", sub.id],
    queryFn: () => api.get<{ events: AuditEvent[]; chain: Chain }>(`/api/submissions/${sub.id}/audit`),
  })
  const total = sub.agent_runs.reduce((a, r) => a + r.cost_usd, 0)
  return (
    <div className="space-y-4">
      <Card className="overflow-hidden p-0">
        <div className="flex items-center justify-between border-b px-5 py-4">
          <div>
            <h3 className="font-semibold">Agent runs</h3>
            <p className="text-sm text-muted-foreground">Every call is logged with model, prompt version, tokens and cost.</p>
          </div>
          <div className="text-sm text-muted-foreground">Total <span className="font-medium text-foreground tabular">${total.toFixed(3)}</span></div>
        </div>
        <Table>
          <TableHeader>
            <TableRow className="bg-muted/40 hover:bg-muted/40">
              <TableHead className="pl-5">Agent</TableHead>
              <TableHead>Model</TableHead>
              <TableHead>Prompt</TableHead>
              <TableHead className="text-right">Tokens in / out</TableHead>
              <TableHead className="text-right">Latency</TableHead>
              <TableHead className="text-right">Cost</TableHead>
              <TableHead className="pr-5">When</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {sub.agent_runs.map((r, i) => (
              <TableRow key={i}>
                <TableCell className="pl-5 font-medium">{r.agent}</TableCell>
                <TableCell className="font-mono text-xs">{r.model_served}{r.fallback_used && <Badge variant="outline" className="ml-2">fallback</Badge>}</TableCell>
                <TableCell className="font-mono text-xs">{r.prompt_version}</TableCell>
                <TableCell className="text-right tabular">{r.input_tokens.toLocaleString()} / {r.output_tokens.toLocaleString()}</TableCell>
                <TableCell className="text-right tabular">{(r.latency_ms / 1000).toFixed(1)}s</TableCell>
                <TableCell className="text-right tabular">${r.cost_usd.toFixed(3)}</TableCell>
                <TableCell className="pr-5 text-xs text-muted-foreground">{dateTime(r.ts)}{r.precomputed && <Badge variant="secondary" className="ml-2">precomputed</Badge>}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Audit trail</CardTitle>
          <CardDescription>
            Append-only and hash-chained. Chain {data?.chain.ok ? <span className="font-medium text-emerald-700">verified</span> : <span className="font-medium text-red-700">broken</span>} across {data?.chain.events_checked ?? "…"} events.
          </CardDescription>
        </CardHeader>
        <CardContent>{data && <AuditTimeline events={data.events} />}</CardContent>
      </Card>
    </div>
  )
}

