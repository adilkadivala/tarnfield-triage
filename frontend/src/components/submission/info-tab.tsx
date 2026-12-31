import { useMutation, useQueryClient } from "@tanstack/react-query"
import { CircleAlert, CircleCheck, CircleHelp, Mail, Send } from "lucide-react"
import { useState } from "react"
import { toast } from "sonner"

import { useMe } from "@/components/app-shell"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { api, dateTime, shortEmail, type SubDetail } from "@/lib/api"

export function InfoTab({ sub }: { sub: SubDetail }) {
  const { data: me } = useMe()
  const qc = useQueryClient()
  const comp = sub.completeness
  const draft = sub.broker_request
  const [to, setTo] = useState(sub.extracted?.broker.email ?? sub.broker_email)
  const [subject, setSubject] = useState(draft?.subject ?? "")
  const [body, setBody] = useState(draft?.body ?? "")

  const send = useMutation({
    mutationFn: () => api.post(`/api/submissions/${sub.id}/broker-request`, { to_addr: to, subject, body }),
    onSuccess: () => {
      toast.success("Sent to the broker (demo outbox) and logged")
      qc.invalidateQueries({ queryKey: ["submission", sub.id] })
    },
  })

  return (
    <div className="grid items-start gap-4 lg:grid-cols-[1fr_1.3fr]">
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Completeness</CardTitle>
          <CardDescription>
            Checked by code against what underwriting needs to price the risk.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {!comp || comp.missing.length === 0 ? (
            <div className="flex items-center gap-2 rounded-lg bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
              <CircleCheck className="size-4" /> Everything required is in the file.
            </div>
          ) : (
            <ul className="space-y-2">
              {comp.missing.map((m) => (
                <li key={m.item} className="flex gap-3 rounded-lg border px-3 py-2.5 text-sm">
                  {m.severity === "required" ? <CircleAlert className="mt-0.5 size-4 shrink-0 text-amber-600" /> : <CircleHelp className="mt-0.5 size-4 shrink-0 text-sky-600" />}
                  <div>
                    <div>{m.item}</div>
                    <div className="text-xs text-muted-foreground">{m.severity === "required" ? "Required" : "Clarify"} · <code>{m.field}</code></div>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      <div className="space-y-4">
        {draft ? (
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base"><Mail className="size-4" /> Broker request</CardTitle>
              <CardDescription>Drafted by the broker agent. Edit before sending; the sent version is what goes on the record.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {draft.internal_note && <p className="rounded-md bg-muted px-3 py-2 text-xs text-muted-foreground">Note for you: {draft.internal_note}</p>}
              <div className="grid grid-cols-[60px_1fr] items-center gap-2 text-sm">
                <span className="text-muted-foreground">To</span>
                <Input value={to} onChange={(e) => setTo(e.target.value)} />
                <span className="text-muted-foreground">Subject</span>
                <Input value={subject} onChange={(e) => setSubject(e.target.value)} />
              </div>
              <Textarea value={body} onChange={(e) => setBody(e.target.value)} rows={14} className="font-mono text-[13px] leading-relaxed" />
              <div className="flex items-center justify-between">
                <span className="text-xs text-muted-foreground">{body.trim() !== draft.body.trim() ? "Edited from the agent draft" : "Agent draft, unedited"}</span>
                <Button onClick={() => send.mutate()} disabled={!me?.can_work || send.isPending || sub.status === "processing"}>
                  <Send /> Send to broker
                </Button>
              </div>
            </CardContent>
          </Card>
        ) : (
          <Card><CardContent className="py-8 text-center text-sm text-muted-foreground">Nothing to ask the broker: no request was drafted.</CardContent></Card>
        )}
        {sub.outbox.length > 0 && (
          <Card size="sm">
            <CardHeader><CardTitle className="text-sm">Sent</CardTitle></CardHeader>
            <CardContent className="space-y-2">
              {sub.outbox.map((o) => (
                <div key={o.id} className="rounded-md border px-3 py-2 text-sm">
                  <div className="font-medium">{o.subject}</div>
                  <div className="text-xs text-muted-foreground">To {o.to_addr} · by {shortEmail(o.sent_by)} · {dateTime(o.ts)}</div>
                </div>
              ))}
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  )
}
