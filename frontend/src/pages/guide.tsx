import { useQuery } from "@tanstack/react-query"

import { PageHeader } from "@/components/app-shell"
import { OutcomeBadge } from "@/components/badges"
import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { api, money, type Outcome } from "@/lib/api"

interface Guide {
  version: string; effective: string; owner: string; authority_note: string; sha256: string
  licensed_states: string[]; authority_limits_usd: Record<string, number>
  sections: { id: string; title: string; rules: { id: string; title: string; outcome: Outcome; check: string; text: string }[] }[]
}

export default function GuidePage() {
  const { data: g } = useQuery({ queryKey: ["guide"], queryFn: () => api.get<Guide>("/api/guide") })
  if (!g) return <Skeleton className="h-96 w-full" />
  return (
    <>
      <PageHeader
        title="Appetite guide"
        description={<>Version {g.version}, effective {g.effective}, owned by {g.owner}. Every agent finding cites a rule id from this guide.</>}
      />
      <div className="grid items-start gap-6 lg:grid-cols-[280px_1fr]">
        <div className="space-y-4 lg:sticky lg:top-20">
          <Card size="sm">
            <CardHeader><CardTitle className="text-sm">Authority limits</CardTitle></CardHeader>
            <CardContent className="space-y-1.5 text-sm">
              {Object.entries(g.authority_limits_usd).map(([k, v]) => (
                <div key={k} className="flex justify-between"><span className="capitalize text-muted-foreground">{k.replace("_", " ")}</span><span className="font-medium tabular">{money(v)}</span></div>
              ))}
            </CardContent>
          </Card>
          <Card size="sm">
            <CardHeader><CardTitle className="text-sm">Licensed states</CardTitle></CardHeader>
            <CardContent className="flex flex-wrap gap-1">{g.licensed_states.map((s) => <Badge key={s} variant="secondary" className="font-mono">{s}</Badge>)}</CardContent>
          </Card>
          <p className="text-xs text-muted-foreground">{g.authority_note}</p>
          <p className="font-mono text-[11px] break-all text-muted-foreground">sha256 {g.sha256}</p>
        </div>
        <div className="space-y-4">
          {g.sections.map((s) => (
            <Card key={s.id}>
              <CardHeader><CardTitle className="text-base">{s.title}</CardTitle><CardDescription className="font-mono">{s.id}</CardDescription></CardHeader>
              <CardContent className="divide-y">
                {s.rules.map((r) => (
                  <div key={r.id} className="grid gap-2 py-3 first:pt-0 last:pb-0 sm:grid-cols-[110px_1fr_auto]">
                    <div className="font-mono text-xs font-semibold">{r.id}</div>
                    <div>
                      <div className="text-sm font-medium">{r.title}</div>
                      <p className="mt-0.5 text-sm text-muted-foreground">{r.text}</p>
                    </div>
                    <div className="flex items-start gap-1.5">
                      <OutcomeBadge outcome={r.outcome} />
                      <Badge variant={r.check === "code" ? "secondary" : "outline"}>{r.check === "code" ? "Code" : "Agent"}</Badge>
                    </div>
                  </div>
                ))}
              </CardContent>
            </Card>
          ))}
        </div>
      </div>
    </>
  )
}
