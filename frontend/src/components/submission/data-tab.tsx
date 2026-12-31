import { useMutation, useQueryClient } from "@tanstack/react-query"
import { GitCompareArrows, Pencil, X } from "lucide-react"
import { useState } from "react"
import { toast } from "sonner"

import { useMe } from "@/components/app-shell"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { api, money, num, type Extracted, type Location, type SubDetail } from "@/lib/api"
import { cn } from "@/lib/utils"

type Kind = "text" | "money" | "int" | "float" | "year"

const TOP: { key: keyof Extracted; label: string; kind: Kind }[] = [
  { key: "insured_name", label: "Insured", kind: "text" },
  { key: "dba", label: "DBA", kind: "text" },
  { key: "fein", label: "FEIN", kind: "text" },
  { key: "naics_code", label: "NAICS", kind: "text" },
  { key: "primary_state", label: "Primary state", kind: "text" },
  { key: "mailing_address", label: "Mailing address", kind: "text" },
  { key: "years_in_business", label: "Years in business", kind: "int" },
  { key: "annual_revenue_usd", label: "Annual revenue", kind: "money" },
  { key: "employees", label: "Employees", kind: "int" },
  { key: "requested_effective_date", label: "Effective date", kind: "text" },
  { key: "gl_limit_per_occurrence", label: "GL per occurrence", kind: "money" },
  { key: "gl_limit_aggregate", label: "GL aggregate", kind: "money" },
]

const LOC: { key: keyof Location; label: string; kind: Kind; w?: string }[] = [
  { key: "address", label: "Address", kind: "text", w: "min-w-44" },
  { key: "city", label: "City", kind: "text", w: "min-w-28" },
  { key: "state", label: "St", kind: "text", w: "w-14" },
  { key: "occupancy", label: "Occupancy", kind: "text", w: "min-w-40" },
  { key: "construction", label: "Construction", kind: "text", w: "min-w-36" },
  { key: "year_built", label: "Built", kind: "year", w: "w-20" },
  { key: "sprinklered", label: "Sprinklers", kind: "text", w: "w-24" },
  { key: "protection_class", label: "PC", kind: "int", w: "w-14" },
  { key: "distance_to_coast_miles", label: "Coast mi", kind: "float", w: "w-20" },
  { key: "roof_updated_year", label: "Roof upd.", kind: "year", w: "w-20" },
  { key: "tiv", label: "TIV", kind: "money", w: "w-32" },
]

function show(v: unknown, kind: Kind) {
  if (v === null || v === undefined || v === "") return <span className="text-muted-foreground/60">—</span>
  if (kind === "money") return money(v as number, false)
  if (kind === "year") return String(v)
  if (kind === "int" || kind === "float") return num(v as number)
  return String(v)
}

export function DataTab({ sub }: { sub: SubDetail }) {
  const ext = sub.extracted!
  const { data: me } = useMe()
  const qc = useQueryClient()
  const [editing, setEditing] = useState(false)
  const [changes, setChanges] = useState<Record<string, string>>({})
  const [note, setNote] = useState("")
  const canEdit = !!me?.can_work && sub.status !== "decided" && sub.status !== "processing"

  const save = useMutation({
    mutationFn: () => api.post<{ changes: unknown[] }>(`/api/submissions/${sub.id}/fields`, { changes, note, rerun: true }),
    onSuccess: (r) => {
      toast.success(`${r.changes.length} correction${r.changes.length > 1 ? "s" : ""} saved. Agents are reassessing.`)
      setEditing(false)
      setChanges({})
      setNote("")
      qc.invalidateQueries({ queryKey: ["submission", sub.id] })
      qc.invalidateQueries({ queryKey: ["submissions"] })
    },
  })

  const field = (name: string, value: unknown, kind: Kind, className?: string) => {
    if (!editing) return show(value, kind)
    const current = name in changes ? changes[name] : value == null ? "" : String(value)
    return (
      <Input
        value={current}
        onChange={(e) => setChanges((c) => ({ ...c, [name]: e.target.value }))}
        className={cn("h-7 px-2 text-sm", name in changes && "border-amber-400 bg-amber-50", className)}
      />
    )
  }

  const conflictFields = new Set(ext.conflicts.map((c) => c.field.split(".")[0].split("[")[0]))

  return (
    <div className="space-y-4">
      {ext.conflicts.length > 0 && (
        <Card className="border-amber-200 bg-amber-50/50">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base text-amber-900"><GitCompareArrows className="size-4" /> Documents disagree</CardTitle>
            <CardDescription>The intake agent found {ext.conflicts.length} value{ext.conflicts.length > 1 ? "s" : ""} that differ between documents. Confirm with the broker or correct below.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {ext.conflicts.map((c) => (
              <div key={c.field} className="rounded-lg border border-amber-200 bg-card p-3">
                <div className="mb-2 font-mono text-xs font-semibold">{c.field}</div>
                <div className="grid gap-2 sm:grid-cols-2">
                  {c.values.map((v) => (
                    <div key={v.source} className="rounded-md bg-muted/60 px-3 py-2">
                      <div className="text-[11px] text-muted-foreground">{v.source}</div>
                      <div className="text-sm font-medium">{v.value}</div>
                    </div>
                  ))}
                </div>
                <p className="mt-2 text-xs text-muted-foreground">{c.note}</p>
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader className="flex flex-row items-start justify-between">
          <div>
            <CardTitle className="text-base">Extracted data</CardTitle>
            <CardDescription>What the intake agent read from the documents. Corrections are logged with their source and trigger a reassessment.</CardDescription>
          </div>
          {canEdit && !editing && <Button variant="outline" size="sm" onClick={() => setEditing(true)}><Pencil /> Correct data</Button>}
          {editing && <Button variant="ghost" size="sm" onClick={() => { setEditing(false); setChanges({}) }}><X /> Cancel</Button>}
        </CardHeader>
        <CardContent className="space-y-6">
          <dl className="grid gap-x-8 gap-y-3 sm:grid-cols-2 lg:grid-cols-3">
            {TOP.map((f) => (
              <div key={f.key}>
                <dt className="text-xs text-muted-foreground">{f.label}</dt>
                <dd className={cn("text-sm font-medium", !editing && ext[f.key] == null && "font-normal")}>{field(`top.${f.key}`, ext[f.key], f.kind)}</dd>
              </div>
            ))}
            <div>
              <dt className="text-xs text-muted-foreground">Broker</dt>
              <dd className="text-sm font-medium">{ext.broker.agency_name} · {ext.broker.contact_name}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Lines requested</dt>
              <dd className="text-sm font-medium">{ext.lines_requested.map((l) => l.replace("_", " ")).join(", ")}</dd>
            </div>
          </dl>

          <div>
            <h3 className="mb-2 text-sm font-semibold">Locations {conflictFields.has("locations") && <span className="ml-1 text-xs font-normal text-amber-700">· see conflicts above</span>}</h3>
            <div className="overflow-x-auto rounded-lg border">
              <Table>
                <TableHeader>
                  <TableRow className="bg-muted/40 hover:bg-muted/40">
                    <TableHead className="w-10 pl-3">#</TableHead>
                    {LOC.map((c) => <TableHead key={c.key} className={cn(c.kind === "money" && "text-right")}>{c.label}</TableHead>)}
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {ext.locations.map((l) => (
                    <TableRow key={l.loc_no}>
                      <TableCell className="pl-3 text-muted-foreground tabular">{l.loc_no}</TableCell>
                      {LOC.map((c) => (
                        <TableCell key={c.key} className={cn("text-sm", c.kind === "money" && "text-right tabular", editing && c.w)}>
                          {field(`loc.${l.loc_no}.${c.key}`, l[c.key], c.kind)}
                        </TableCell>
                      ))}
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </div>

          {editing && (
            <div className="flex flex-wrap items-end gap-3 rounded-lg border border-amber-200 bg-amber-50/60 p-4">
              <div className="min-w-72 flex-1 space-y-1.5">
                <label className="text-sm font-medium">Source of the corrected values</label>
                <Input value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Broker email 12/30, confirmed by phone" className="bg-card" />
              </div>
              <span className="pb-2 text-sm text-muted-foreground">{Object.keys(changes).length} changed</span>
              <Button disabled={Object.keys(changes).length === 0 || note.trim().length < 5 || save.isPending} onClick={() => save.mutate()}>
                Save and reassess
              </Button>
            </div>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card size="sm">
          <CardHeader><CardTitle className="text-sm">Loss history</CardTitle>
            <CardDescription>
              {ext.loss_history.carrier ?? "Carrier unknown"} · {ext.loss_history.years_covered ?? "?"} years · valued {ext.loss_history.valued_as_of ?? "—"}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="grid grid-cols-3 gap-3">
              {[["Incurred", money(ext.loss_history.total_incurred)], ["Premium", money(ext.loss_history.total_premium)],
                ["Loss ratio", ext.loss_history.loss_ratio == null ? "—" : `${Math.round(ext.loss_history.loss_ratio * 100)}%`]].map(([k, v]) => (
                <div key={k} className="rounded-md bg-muted/60 px-3 py-2">
                  <div className="text-[11px] text-muted-foreground">{k}</div>
                  <div className="font-semibold tabular">{v}</div>
                </div>
              ))}
            </div>
            {ext.loss_history.claims.length === 0 ? <p className="text-sm text-muted-foreground">No claims listed.</p> : (
              <ul className="divide-y text-sm">
                {ext.loss_history.claims.map((c, i) => (
                  <li key={i} className="flex justify-between gap-3 py-2">
                    <span><span className="text-muted-foreground">{c.date} · {c.line} · </span>{c.description}</span>
                    <span className="shrink-0 tabular">{money(c.incurred)} <span className="text-xs text-muted-foreground">{c.status}</span></span>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
        <Card size="sm">
          <CardHeader><CardTitle className="text-sm">Intake notes</CardTitle><CardDescription>What the agent assumed or could not find.</CardDescription></CardHeader>
          <CardContent>
            <ul className="space-y-2 text-sm">
              {ext.extraction_notes.map((n) => (
                <li key={n} className={cn("flex gap-2", /red flag/i.test(n) && "font-medium text-red-700")}>
                  <span className="mt-2 size-1 shrink-0 rounded-full bg-foreground/40" />{n}
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
