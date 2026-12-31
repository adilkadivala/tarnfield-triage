import { useQuery } from "@tanstack/react-query"
import { Inbox, Paperclip, Search, Upload } from "lucide-react"
import { useMemo, useState } from "react"
import { Link, useNavigate } from "react-router-dom"

import { PageHeader, useMe } from "@/components/app-shell"
import { Confidence, RecBadge, RuleChip, StatusBadge } from "@/components/badges"
import { buttonVariants } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { ago, api, money, shortEmail, type SubSummary } from "@/lib/api"

type View = "open" | "ready" | "inbox" | "decided" | "all"

const FILTERS: Record<View, (s: SubSummary) => boolean> = {
  open: (s) => ["needs_info", "ready", "referred", "processing", "failed"].includes(s.status),
  ready: (s) => s.status === "ready" || s.status === "referred",
  inbox: (s) => s.status === "inbox",
  decided: (s) => s.status === "decided",
  all: () => true,
}

export default function Queue() {
  const navigate = useNavigate()
  const { data: me } = useMe()
  const [view, setView] = useState<View>("open")
  const [q, setQ] = useState("")
  const { data, isLoading } = useQuery({
    queryKey: ["submissions"],
    queryFn: () => api.get<{ submissions: SubSummary[] }>("/api/submissions"),
    refetchInterval: (query) => (query.state.data?.submissions.some((s) => s.status === "processing") ? 3000 : false),
  })
  const subs = data?.submissions ?? []
  const counts = useMemo(
    () => Object.fromEntries((Object.keys(FILTERS) as View[]).map((k) => [k, subs.filter(FILTERS[k]).length])),
    [subs],
  )
  const rows = subs
    .filter(FILTERS[view])
    .filter((s) => !q || `${s.id} ${s.insured_name} ${s.broker_agency} ${s.subject}`.toLowerCase().includes(q.toLowerCase()))

  return (
    <>
      <PageHeader
        title="Submission queue"
        description="Agents have done the first read on every open file. Files ready for a decision come first."
        actions={
          me?.can_work && (
            <Link to="/upload" className={buttonVariants()}>
              <Upload /> Upload submission
            </Link>
          )
        }
      />

      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <Tabs value={view} onValueChange={(v) => setView(v as View)}>
          <TabsList>
            {([["open", "Open"], ["ready", "Ready to decide"], ["inbox", "New in inbox"], ["decided", "Decided"], ["all", "All"]] as const).map(([k, label]) => (
              <TabsTrigger key={k} value={k} className="px-3">
                {label}
                <span className="ml-1 rounded bg-foreground/5 px-1.5 text-[11px] tabular text-muted-foreground">{counts[k] ?? 0}</span>
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>
        <div className="relative w-72">
          <Search className="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search insured, broker, ID" className="pl-8" />
        </div>
      </div>

      <Card className="overflow-hidden p-0">
        <Table>
          <TableHeader>
            <TableRow className="bg-muted/40 hover:bg-muted/40">
              <TableHead className="w-[110px] pl-4">Submission</TableHead>
              <TableHead>Insured</TableHead>
              <TableHead>Broker</TableHead>
              <TableHead className="text-right">TIV</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>{view === "decided" ? "Decision" : "Agent recommendation"}</TableHead>
              <TableHead>Rules triggered</TableHead>
              <TableHead className="pr-4 text-right">Received</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {isLoading &&
              [1, 2, 3, 4].map((i) => (
                <TableRow key={i}>
                  <TableCell colSpan={8} className="px-4"><Skeleton className="h-8 w-full" /></TableCell>
                </TableRow>
              ))}
            {!isLoading && rows.length === 0 && (
              <TableRow>
                <TableCell colSpan={8} className="py-16 text-center text-muted-foreground">
                  <Inbox className="mx-auto mb-2 size-6" />
                  Nothing here.
                </TableCell>
              </TableRow>
            )}
            {rows.map((s) => (
              <TableRow key={s.id} className="cursor-pointer" onClick={() => navigate(`/submissions/${s.id}`)}>
                <TableCell className="pl-4 align-top font-mono text-xs font-medium text-primary">{s.id}</TableCell>
                <TableCell className="max-w-[340px] align-top whitespace-normal">
                  <div className="font-medium">{s.insured_name ?? s.subject}</div>
                  <div className="line-clamp-1 text-xs text-muted-foreground">
                    {s.business_description ?? (
                      <span className="inline-flex items-center gap-1"><Paperclip className="size-3" />{s.files.length} files from {s.broker_email}</span>
                    )}
                  </div>
                </TableCell>
                <TableCell className="align-top text-sm whitespace-normal text-muted-foreground">{s.broker_agency ?? s.broker_email}</TableCell>
                <TableCell className="text-right align-top font-medium tabular">{money(s.tiv)}</TableCell>
                <TableCell className="align-top">
                  <div className="flex flex-col items-start gap-1">
                    <StatusBadge status={s.status} />
                    {s.status === "needs_info" && s.missing_required ? (
                      <span className="text-xs text-muted-foreground">{s.missing_required} items missing</span>
                    ) : null}
                  </div>
                </TableCell>
                <TableCell className="align-top">
                  {view === "decided" || s.status === "decided" ? (
                    <div className="flex flex-col items-start gap-1">
                      <RecBadge rec={s.decision} />
                      <span className="text-xs text-muted-foreground">by {shortEmail(s.decided_by)}</span>
                    </div>
                  ) : (
                    <div className="flex flex-col items-start gap-1">
                      <RecBadge rec={s.recommendation} />
                      <Confidence level={s.confidence} />
                    </div>
                  )}
                </TableCell>
                <TableCell className="align-top">
                  <div className="flex max-w-[220px] flex-wrap gap-1">
                    {s.blocking_rules.slice(0, 3).map((r) => <RuleChip key={r.rule_id} id={r.rule_id} outcome={r.outcome} />)}
                    {s.blocking_rules.length > 3 && <span className="text-xs text-muted-foreground">+{s.blocking_rules.length - 3}</span>}
                  </div>
                </TableCell>
                <TableCell className="pr-4 text-right align-top text-xs text-muted-foreground">{ago(s.received_at)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Card>
      {view === "inbox" && counts.inbox > 0 && (
        <p className="mt-3 text-sm text-muted-foreground">
          Open a new file and press <span className="font-medium text-foreground">Run agents</span> to triage it live.
        </p>
      )}
    </>
  )
}
