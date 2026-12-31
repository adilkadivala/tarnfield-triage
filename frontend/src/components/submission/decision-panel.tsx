import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Check, Gavel, Lock, Server, TriangleAlert } from "lucide-react"
import { useState } from "react"
import { toast } from "sonner"

import { useMe } from "@/components/app-shell"
import { Confidence, RecBadge } from "@/components/badges"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Separator } from "@/components/ui/separator"
import { Textarea } from "@/components/ui/textarea"
import { api, dateTime, money, shortEmail, type Rec, type SubDetail } from "@/lib/api"
import { cn } from "@/lib/utils"

const CHOICES: { value: Rec; label: string; hint: string; tone: string }[] = [
  { value: "QUOTE", label: "Quote", hint: "Proceed to pricing", tone: "data-[on=true]:border-emerald-500 data-[on=true]:bg-emerald-50 data-[on=true]:text-emerald-800" },
  { value: "DECLINE", label: "Decline", hint: "Outside appetite", tone: "data-[on=true]:border-red-500 data-[on=true]:bg-red-50 data-[on=true]:text-red-800" },
  { value: "REFER", label: "Refer", hint: "To senior UW", tone: "data-[on=true]:border-amber-500 data-[on=true]:bg-amber-50 data-[on=true]:text-amber-900" },
]

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3 py-1.5 text-sm">
      <span className="text-muted-foreground">{label}</span>
      <span className="text-right font-medium">{children}</span>
    </div>
  )
}

export function DecisionPanel({ sub }: { sub: SubDetail }) {
  const { data: me } = useMe()
  const qc = useQueryClient()
  const [choice, setChoice] = useState<Rec | null>(null)
  const [reason, setReason] = useState("")

  const decide = useMutation({
    mutationFn: () => api.post(`/api/submissions/${sub.id}/decision`, { decision: choice, reason }),
    onSuccess: () => {
      toast.success(choice === "REFER" ? "Referred to a senior underwriter" : "Decision recorded on the audit trail")
      setChoice(null)
      setReason("")
      qc.invalidateQueries({ queryKey: ["submission", sub.id] })
      qc.invalidateQueries({ queryKey: ["submissions"] })
    },
  })
  const push = useMutation({
    mutationFn: () => api.post(`/api/submissions/${sub.id}/policy-system`),
    onSuccess: () => {
      toast.success("Record sent to the policy system")
      qc.invalidateQueries({ queryKey: ["submission", sub.id] })
    },
  })

  if (!me) return null
  const risk = sub.risk
  const tiv = risk?.total_tiv ?? sub.tiv ?? 0
  const authority = me.acting.authority_usd
  const hard = sub.appetite?.hard_outcome
  const isSenior = me.acting.role === "senior_underwriter"

  const blockedReason = (c: Rec): string | null => {
    if (c === "QUOTE" && tiv > authority) return `TIV ${money(tiv)} is above your ${money(authority)} authority.`
    if (c === "QUOTE" && hard === "REFER" && !isSenior) return "The appetite guide requires a referral."
    if (c === "REFER" && isSenior) return "Senior underwriters quote or decline referred files."
    if (sub.status === "referred" && !isSenior && c !== "REFER") return "Referred: a senior underwriter decides."
    return null
  }

  const outstanding = (sub.completeness?.missing ?? []).filter((m) => m.severity === "required")
  const overrides = choice && risk && choice !== risk.recommendation

  return (
    <Card className="gap-0">
      <CardHeader className="pb-4">
        <CardTitle className="flex items-center gap-2"><Gavel className="size-4" /> Decision</CardTitle>
        <CardDescription>The agents advise. An underwriter decides, and the reason goes on the record.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div>
          <Row label="Agent recommends">
            <span className="flex items-center gap-2"><RecBadge rec={risk?.recommendation} /></span>
          </Row>
          {risk && <Row label="Confidence"><Confidence level={risk.confidence} /></Row>}
          <Row label="Strongest rule outcome">
            <span className={cn(hard === "DECLINE" && "text-red-700", hard === "REFER" && "text-amber-700")}>{hard ?? "—"}</span>
          </Row>
          <Row label="Total insured value"><span className="tabular">{money(tiv)}</span></Row>
          {me.can_decide && (
            <Row label="Your authority">
              <span className={cn("tabular", tiv > authority && "text-red-700")}>{money(authority)}</span>
            </Row>
          )}
        </div>

        <Separator />

        {sub.status === "decided" ? (
          <div className="space-y-3">
            <div className="rounded-lg border bg-muted/40 p-4">
              <div className="mb-2 flex items-center justify-between">
                <RecBadge rec={sub.decision} size="lg" />
                {risk && sub.decision !== risk.recommendation && (
                  <span className="text-xs font-medium text-amber-700">Overrode agent</span>
                )}
              </div>
              <p className="text-sm">“{sub.decision_reason}”</p>
              <p className="mt-2 text-xs text-muted-foreground">{sub.decided_by} · {dateTime(sub.decided_at)}</p>
            </div>
            {sub.policy_records.length > 0 ? (
              <Alert>
                <Server />
                <AlertDescription>
                  Sent to the policy system as <span className="font-mono">{sub.policy_records[0].record.pas_reference}</span> by{" "}
                  {shortEmail(sub.policy_records[0].pushed_by)}.
                </AlertDescription>
              </Alert>
            ) : (
              me.can_work && (
                <Button variant="outline" className="w-full" onClick={() => push.mutate()} disabled={push.isPending}>
                  <Server /> Send to policy system
                </Button>
              )
            )}
          </div>
        ) : !risk ? (
          <p className="text-sm text-muted-foreground">Run the agents first. A decision needs a triaged file.</p>
        ) : !me.can_decide ? (
          <Alert>
            <Lock />
            <AlertDescription>
              {me.acting.role === "assistant" ? "Assistants prepare files; underwriters decide." : "Read-only role."}
              {me.is_reviewer && " Switch persona in the top-right menu to decide."}
            </AlertDescription>
          </Alert>
        ) : (
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault()
              decide.mutate()
            }}
          >
            {sub.status === "referred" && (
              <Alert className="border-violet-200 bg-violet-50 text-violet-900">
                <TriangleAlert />
                <AlertDescription className="text-violet-900">Referred to {shortEmail(sub.assigned_to)}. Awaiting a senior decision.</AlertDescription>
              </Alert>
            )}
            <div className="grid grid-cols-3 gap-2">
              {CHOICES.map((c) => {
                const blocked = blockedReason(c.value)
                return (
                  <button
                    type="button"
                    key={c.value}
                    data-on={choice === c.value}
                    disabled={!!blocked}
                    title={blocked ?? undefined}
                    onClick={() => setChoice(c.value)}
                    className={cn(
                      "flex flex-col items-center gap-0.5 rounded-lg border px-2 py-2.5 text-sm font-medium transition-colors hover:bg-muted disabled:cursor-not-allowed disabled:opacity-40",
                      c.tone,
                    )}
                  >
                    <span className="flex items-center gap-1">{choice === c.value && <Check className="size-3.5" />}{c.label}</span>
                    <span className="text-[11px] font-normal text-muted-foreground">{c.hint}</span>
                  </button>
                )
              })}
            </div>
            {CHOICES.map((c) => blockedReason(c.value)).filter(Boolean).length > 0 && (
              <ul className="space-y-1 text-xs text-muted-foreground">
                {CHOICES.map((c) => ({ c, r: blockedReason(c.value) })).filter((x) => x.r).map(({ c, r }) => (
                  <li key={c.value} className="flex gap-1.5"><Lock className="mt-0.5 size-3 shrink-0" />{c.label}: {r}</li>
                ))}
              </ul>
            )}
            {overrides && (
              <p className="rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-900">
                This differs from the agent's {risk.recommendation.toLowerCase()}. It will be logged as an override; say why.
              </p>
            )}
            {choice === "QUOTE" && outstanding.length > 0 && (
              <p className="rounded-md bg-muted px-3 py-2 text-xs text-muted-foreground">
                {outstanding.length} required item{outstanding.length > 1 ? "s are" : " is"} still outstanding and will be recorded with the decision.
              </p>
            )}
            <div className="space-y-1.5">
              <label className="text-sm font-medium">Reason <span className="font-normal text-muted-foreground">(on the regulatory record)</span></label>
              <Textarea
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                rows={4}
                placeholder="What you relied on. If you differ from the agent, say why."
              />
              <p className={cn("text-right text-[11px]", reason.trim().length < 20 ? "text-muted-foreground" : "text-emerald-700")}>
                {reason.trim().length}/20 characters minimum
              </p>
            </div>
            <Button type="submit" className="w-full" size="lg" disabled={!choice || reason.trim().length < 20 || decide.isPending}>
              Record decision
            </Button>
          </form>
        )}
      </CardContent>
    </Card>
  )
}
