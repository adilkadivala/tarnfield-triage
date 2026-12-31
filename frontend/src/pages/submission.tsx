import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Bot, Check, ChevronRight, Download, FileText, Loader2, Play, Printer, RotateCw, TriangleAlert } from "lucide-react"
import { Link, useParams, useSearchParams } from "react-router-dom"
import { toast } from "sonner"

import { useMe } from "@/components/app-shell"
import { StatusBadge } from "@/components/badges"
import { DataTab } from "@/components/submission/data-tab"
import { DecisionPanel } from "@/components/submission/decision-panel"
import { InfoTab } from "@/components/submission/info-tab"
import { AppetiteTab, BriefTab, DocumentsTab, RunsTab } from "@/components/submission/tabs"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button, buttonVariants } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { api, dateTime, money, type SubDetail } from "@/lib/api"
import { cn } from "@/lib/utils"

const STEPS = [
  { key: "intake", label: "Intake agent", hint: "Reading every document into a structured record" },
  { key: "checks", label: "Rule checks", hint: "Code checks, completeness, policy system lookup" },
  { key: "appetite", label: "Appetite agent", hint: "Judgement rules from the appetite guide" },
  { key: "risk", label: "Risk agent", hint: "Underwriter brief and recommendation" },
  { key: "broker_request", label: "Broker request agent", hint: "Drafting questions for anything missing" },
]

function Progress({ step }: { step: string | null }) {
  const idx = STEPS.findIndex((s) => s.key === step)
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><Loader2 className="size-4 animate-spin" /> Agents are working on this file</CardTitle>
        <CardDescription>About a minute. You can leave this page; the queue updates when it's done.</CardDescription>
      </CardHeader>
      <CardContent>
        <ol className="space-y-3">
          {STEPS.map((s, i) => {
            const done = idx > i
            const active = idx === i || (idx === -1 && i === 0)
            return (
              <li key={s.key} className="flex items-center gap-3">
                <span className={cn("grid size-7 place-items-center rounded-full border text-xs",
                  done && "border-emerald-500 bg-emerald-500 text-white", active && "border-primary text-primary")}>
                  {done ? <Check className="size-3.5" /> : active ? <Loader2 className="size-3.5 animate-spin" /> : i + 1}
                </span>
                <div>
                  <div className={cn("text-sm font-medium", !done && !active && "text-muted-foreground")}>{s.label}</div>
                  <div className="text-xs text-muted-foreground">{s.hint}</div>
                </div>
              </li>
            )
          })}
        </ol>
      </CardContent>
    </Card>
  )
}

export default function Submission() {
  const { id } = useParams()
  const [params, setParams] = useSearchParams()
  const { data: me } = useMe()
  const qc = useQueryClient()
  const { data: sub, isLoading } = useQuery({
    queryKey: ["submission", id],
    queryFn: () => api.get<SubDetail>(`/api/submissions/${id}`),
    refetchInterval: (q) => (q.state.data?.status === "processing" ? 2000 : false),
  })

  const run = useMutation({
    mutationFn: (reassess: boolean) => api.post(`/api/submissions/${id}/triage`, { reassess }),
    onSuccess: () => {
      toast.success("Agents started")
      qc.invalidateQueries({ queryKey: ["submission", id] })
      qc.invalidateQueries({ queryKey: ["submissions"] })
      qc.invalidateQueries({ queryKey: ["me"] })
    },
  })

  if (isLoading || !sub) {
    return <div className="space-y-4"><Skeleton className="h-10 w-96" /><Skeleton className="h-96 w-full" /></div>
  }

  const ext = sub.extracted
  const triaged = !!sub.risk && sub.status !== "processing"
  const tab = params.get("tab") ?? "brief"
  const missing = sub.completeness?.missing.length ?? 0

  return (
    <>
      <nav className="mb-3 flex items-center gap-1 text-xs text-muted-foreground">
        <Link to="/queue" className="hover:text-foreground">Queue</Link>
        <ChevronRight className="size-3" />
        <span className="font-mono">{sub.id}</span>
      </nav>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-2xl font-semibold">
            {sub.insured_name ?? sub.subject}
            {ext?.dba && <span className="ml-2 font-normal text-muted-foreground">dba {ext.dba}</span>}
          </h1>
          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted-foreground">
            <StatusBadge status={sub.status} />
            <span>{ext?.broker.agency_name ?? sub.broker_email}{ext?.broker.contact_name && ` · ${ext.broker.contact_name}`}</span>
            <span>Received {dateTime(sub.received_at)}</span>
            {ext?.requested_effective_date && <span>Effective {ext.requested_effective_date}</span>}
            {sub.tiv != null && <span>TIV <span className="font-medium text-foreground tabular">{money(sub.tiv)}</span></span>}
          </div>
        </div>
        <div className="flex items-center gap-2">
          {me?.can_work && triaged && sub.status !== "decided" && (
            <Button variant="outline" size="sm" onClick={() => run.mutate(true)} disabled={run.isPending}>
              <RotateCw /> Re-run agents
            </Button>
          )}
          <a className={buttonVariants({ variant: "outline", size: "sm" })} href={`/api/submissions/${sub.id}/record.json`}>
            <Download /> Export JSON
          </a>
          <Link className={buttonVariants({ variant: "outline", size: "sm" })} to={`/submissions/${sub.id}/record`} target="_blank">
            <Printer /> Decision record
          </Link>
        </div>
      </div>

      {sub.status === "processing" ? (
        <div className="max-w-2xl"><Progress step={sub.run_progress} /></div>
      ) : !triaged ? (
        <div className="grid gap-6 lg:grid-cols-[1fr_360px]">
          <div className="space-y-4">
            {sub.status === "failed" && (
              <Alert variant="destructive">
                <TriangleAlert />
                <AlertTitle>The agent run failed</AlertTitle>
                <AlertDescription>{sub.error}</AlertDescription>
              </Alert>
            )}
            <Card>
              <CardHeader>
                <CardTitle className="text-base">{sub.subject}</CardTitle>
                <CardDescription>From {sub.broker_email}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {sub.email_body && <pre className="font-sans text-sm whitespace-pre-wrap">{sub.email_body}</pre>}
                <div className="flex flex-wrap gap-2">
                  {sub.files_meta.map((f) => (
                    <a key={f.filename} href={`/files/${sub.id}/${f.filename}`} target="_blank" rel="noreferrer"
                      className="inline-flex items-center gap-1.5 rounded-md border bg-muted/40 px-2.5 py-1.5 text-sm hover:bg-muted">
                      <FileText className="size-4 text-muted-foreground" />{f.filename}
                    </a>
                  ))}
                </div>
              </CardContent>
            </Card>
          </div>
          <Card className="h-fit">
            <CardHeader>
              <CardTitle className="flex items-center gap-2"><Bot className="size-4" /> Not triaged yet</CardTitle>
              <CardDescription>Four Claude agents read the documents, check the appetite guide, write a brief and draft any broker questions.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <Button className="w-full" size="lg" disabled={!me?.can_work || run.isPending || me.runs_left === 0} onClick={() => run.mutate(false)}>
                <Play /> Run agents
              </Button>
              <p className="text-xs text-muted-foreground">
                {me?.can_work ? `About $0.30 per run. ${me.runs_left} live runs left for you today.` : "Assistants and underwriters can run the agents."}
              </p>
            </CardContent>
          </Card>
        </div>
      ) : (
        <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
          <Tabs value={tab} onValueChange={(v) => setParams({ tab: v as string }, { replace: true })}>
            <TabsList variant="line" className="mb-2 w-full justify-start border-b pb-0">
              <TabsTrigger value="brief" className="flex-none px-3">Brief</TabsTrigger>
              <TabsTrigger value="appetite" className="flex-none px-3">
                Appetite <span className="rounded bg-foreground/5 px-1.5 text-[11px] text-muted-foreground">{sub.blocking_rules.length}</span>
              </TabsTrigger>
              <TabsTrigger value="data" className="flex-none px-3">
                Extracted data {(ext?.conflicts.length ?? 0) > 0 && <span className="rounded bg-amber-100 px-1.5 text-[11px] text-amber-800">{ext!.conflicts.length} conflicts</span>}
              </TabsTrigger>
              <TabsTrigger value="info" className="flex-none px-3">
                Missing info {missing > 0 && <span className="rounded bg-foreground/5 px-1.5 text-[11px] text-muted-foreground">{missing}</span>}
              </TabsTrigger>
              <TabsTrigger value="documents" className="flex-none px-3">Documents</TabsTrigger>
              <TabsTrigger value="runs" className="flex-none px-3">Agent runs & audit</TabsTrigger>
            </TabsList>
            <TabsContent value="brief"><BriefTab sub={sub} /></TabsContent>
            <TabsContent value="appetite"><AppetiteTab sub={sub} /></TabsContent>
            <TabsContent value="data"><DataTab sub={sub} /></TabsContent>
            <TabsContent value="info"><InfoTab key={sub.broker_request?.subject} sub={sub} /></TabsContent>
            <TabsContent value="documents"><DocumentsTab sub={sub} /></TabsContent>
            <TabsContent value="runs"><RunsTab sub={sub} /></TabsContent>
          </Tabs>
          <div className="sticky top-20"><DecisionPanel sub={sub} /></div>
        </div>
      )}
    </>
  )
}
