import { useQuery } from "@tanstack/react-query"
import { Download, FileCheck2, Link2, Lock, ShieldCheck, ShieldX, UserCheck } from "lucide-react"
import { Link } from "react-router-dom"

import { PageHeader } from "@/components/app-shell"
import { AuditTimeline } from "@/components/audit-timeline"
import { RecBadge, StatusBadge } from "@/components/badges"
import { buttonVariants } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { api, dateTime, shortEmail, type AuditEvent, type Chain, type SubSummary } from "@/lib/api"

const CONTROLS = [
  { icon: UserCheck, t: "A person decides", d: "Only underwriters can record quote, decline or refer. Agents have no write access to decisions." },
  { icon: Lock, t: "Authority enforced", d: "Quotes above an underwriter's TIV limit, or on files the guide says to refer, are blocked server-side." },
  { icon: FileCheck2, t: "Reasons required", d: "Every decision needs a written reason. Disagreeing with the agent is logged as an override." },
  { icon: Link2, t: "Tamper-evident log", d: "Audit events are append-only (database triggers) and SHA-256 hash-chained." },
]

export default function Compliance() {
  const { data } = useQuery({
    queryKey: ["compliance"],
    queryFn: () => api.get<{ chain: Chain; records: SubSummary[]; events: AuditEvent[]; overrides: AuditEvent[] }>("/api/compliance"),
  })
  if (!data) return <Skeleton className="h-96 w-full" />
  const decided = data.records.filter((r) => r.decision || r.status === "referred")

  return (
    <>
      <PageHeader title="Audit & compliance" description="What the agents saw, what they recommended, who decided and why. For regulators and internal audit." />

      <Card className={data.chain.ok ? "mb-6 border-emerald-200 bg-emerald-50/60" : "mb-6 border-red-200 bg-red-50"}>
        <CardContent className="flex flex-wrap items-center gap-4">
          {data.chain.ok ? <ShieldCheck className="size-8 text-emerald-600" /> : <ShieldX className="size-8 text-red-600" />}
          <div className="flex-1">
            <div className="font-semibold">{data.chain.ok ? "Audit chain verified" : `Chain broken at event #${data.chain.broken_at_seq}`}</div>
            <div className="text-sm text-muted-foreground">
              {data.chain.events_checked} events re-hashed from genesis just now.
              {data.chain.head && <> Head <span className="font-mono text-xs">{data.chain.head.slice(0, 24)}…</span></>}
            </div>
          </div>
        </CardContent>
      </Card>

      <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {CONTROLS.map(({ icon: Icon, t, d }) => (
          <Card key={t} size="sm">
            <CardContent className="space-y-1.5">
              <Icon className="size-5 text-primary" />
              <div className="text-sm font-semibold">{t}</div>
              <p className="text-xs text-muted-foreground">{d}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      <Card className="mb-6 overflow-hidden p-0">
        <div className="border-b px-5 py-4">
          <h3 className="font-semibold">Decision records</h3>
          <p className="text-sm text-muted-foreground">Each record bundles input file hashes, every agent output, human edits and the decision.</p>
        </div>
        <Table>
          <TableHeader>
            <TableRow className="bg-muted/40 hover:bg-muted/40">
              <TableHead className="pl-5">Submission</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Agent</TableHead>
              <TableHead>Human</TableHead>
              <TableHead>Decided by</TableHead>
              <TableHead>Reason</TableHead>
              <TableHead className="pr-5 text-right">Export</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {decided.length === 0 && <TableRow><TableCell colSpan={7} className="py-10 text-center text-muted-foreground">No decisions yet.</TableCell></TableRow>}
            {decided.map((r) => (
              <TableRow key={r.id}>
                <TableCell className="pl-5">
                  <Link to={`/submissions/${r.id}`} className="font-medium hover:underline">{r.insured_name}</Link>
                  <div className="font-mono text-xs text-muted-foreground">{r.id}</div>
                </TableCell>
                <TableCell><StatusBadge status={r.status} /></TableCell>
                <TableCell><RecBadge rec={r.recommendation} /></TableCell>
                <TableCell>
                  <div className="flex items-center gap-1.5">
                    <RecBadge rec={r.decision ?? (r.status === "referred" ? "REFER" : null)} />
                    {r.decision && r.decision !== r.recommendation && <span className="text-xs font-medium text-amber-700">override</span>}
                  </div>
                </TableCell>
                <TableCell className="text-sm">{shortEmail(r.decided_by)}<div className="text-xs text-muted-foreground">{dateTime(r.decided_at)}</div></TableCell>
                <TableCell className="max-w-[320px] text-sm whitespace-normal text-muted-foreground">{r.decision_reason ?? "—"}</TableCell>
                <TableCell className="pr-5 text-right">
                  <div className="flex justify-end gap-1">
                    <Link to={`/submissions/${r.id}/record`} target="_blank" className={buttonVariants({ variant: "ghost", size: "sm" })}>View</Link>
                    <a href={`/api/submissions/${r.id}/record.json`} className={buttonVariants({ variant: "ghost", size: "sm" })}><Download /> JSON</a>
                  </div>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Recent activity</CardTitle>
          <CardDescription>The latest 100 events across all submissions, newest first.</CardDescription>
        </CardHeader>
        <CardContent><AuditTimeline events={data.events} showSubmission /></CardContent>
      </Card>
    </>
  )
}
