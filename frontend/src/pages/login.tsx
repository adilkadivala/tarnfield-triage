import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { ArrowRight, FileSearch, Gavel, ScrollText } from "lucide-react"
import { useState } from "react"
import { useNavigate } from "react-router-dom"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { api, ROLE_LABEL, type User } from "@/lib/api"
import { cn } from "@/lib/utils"

export default function Login() {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const { data } = useQuery({ queryKey: ["personas"], queryFn: () => api.get<{ personas: User[] }>("/api/personas") })
  const [email, setEmail] = useState("reviewer@tarnfield.example")
  const [password, setPassword] = useState("")
  const [error, setError] = useState<string | null>(null)

  const login = useMutation({
    mutationFn: () => api.post("/api/login", { email, password }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["me"] })
      navigate("/")
    },
    onError: (e) => setError(e.message),
  })

  return (
    <div className="grid min-h-svh lg:grid-cols-[1.1fr_1fr]">
      <div className="relative hidden flex-col justify-between overflow-hidden bg-primary p-12 text-primary-foreground lg:flex">
        <div className="flex items-center gap-2 text-lg font-semibold">
          <span className="grid size-8 place-items-center rounded-md bg-primary-foreground text-sm font-bold text-primary">T</span>
          Tarnfield Triage
        </div>
        <div className="max-w-lg space-y-8">
          <h1 className="text-4xl leading-tight font-semibold">
            Every submission read, checked and briefed before an underwriter opens it.
          </h1>
          <ul className="space-y-5 text-primary-foreground/80">
            {[
              { icon: FileSearch, t: "Agents extract the application, SOV and loss runs, then check the appetite guide rule by rule." },
              { icon: Gavel, t: "Underwriters decide. Authority limits and referrals are enforced; agents only recommend." },
              { icon: ScrollText, t: "Every input, agent output and decision is written to a hash-chained audit record." },
            ].map(({ icon: Icon, t }) => (
              <li key={t} className="flex gap-3">
                <Icon className="mt-0.5 size-5 shrink-0 text-primary-foreground" />
                <span>{t}</span>
              </li>
            ))}
          </ul>
        </div>
        <p className="text-xs text-primary-foreground/60">Fictional company, people and submissions. Built for the Lyzr take-home.</p>
        <div className="pointer-events-none absolute -right-24 -bottom-24 size-96 rounded-full bg-primary-foreground/5" />
      </div>

      <div className="flex items-center justify-center p-6">
        <Card className="w-full max-w-md">
          <CardHeader>
            <CardTitle className="text-xl">Sign in</CardTitle>
            <CardDescription>Use the reviewer account to switch between every role.</CardDescription>
          </CardHeader>
          <CardContent>
            <form
              className="space-y-5"
              onSubmit={(e) => {
                e.preventDefault()
                setError(null)
                login.mutate()
              }}
            >
              <div className="space-y-2">
                <Label>Account</Label>
                <div className="grid gap-1.5">
                  {data?.personas.map((u) => (
                    <button
                      type="button"
                      key={u.email}
                      onClick={() => setEmail(u.email)}
                      className={cn(
                        "flex items-center justify-between rounded-lg border px-3 py-2 text-left text-sm transition-colors hover:bg-muted",
                        email === u.email && "border-primary bg-primary/5 ring-1 ring-primary",
                      )}
                    >
                      <span>
                        <span className="font-medium">{u.name}</span>
                        <span className="ml-2 text-muted-foreground">{u.role === "reviewer" ? "Reviewer test account" : u.title}</span>
                      </span>
                      <span className="text-xs text-muted-foreground">{u.role === "reviewer" ? "any role" : ROLE_LABEL[u.role]}</span>
                    </button>
                  ))}
                </div>
              </div>
              <div className="space-y-2">
                <Label htmlFor="password">Password</Label>
                <Input id="password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Demo password" autoFocus />
              </div>
              {error && <p className="text-sm text-destructive">{error}</p>}
              <Button type="submit" className="w-full" size="lg" disabled={login.isPending || !password}>
                Sign in <ArrowRight />
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
