import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { ChevronsUpDown, LogOut, ShieldCheck, Sparkles } from "lucide-react"
import { NavLink, Outlet, useNavigate } from "react-router-dom"
import { toast } from "sonner"

import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuGroup, DropdownMenuItem, DropdownMenuLabel,
  DropdownMenuRadioGroup, DropdownMenuRadioItem, DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { api, ROLE_LABEL, type Me } from "@/lib/api"
import { cn } from "@/lib/utils"

export function useMe() {
  return useQuery({ queryKey: ["me"], queryFn: () => api.get<Me>("/api/me"), retry: false, staleTime: 15_000 })
}

function initials(name: string) {
  return name.split(" ").map((p) => p[0]).join("").slice(0, 2)
}

const NAV = [
  { to: "/queue", label: "Queue" },
  { to: "/dashboard", label: "Dashboard" },
  { to: "/compliance", label: "Audit & compliance" },
  { to: "/guide", label: "Appetite guide" },
]

export function AppShell() {
  const { data: me } = useMe()
  const qc = useQueryClient()
  const navigate = useNavigate()

  const actAs = useMutation({
    mutationFn: (email: string) => api.post("/api/act-as", { email }),
    onSuccess: async () => {
      await qc.invalidateQueries()
      toast.success("Persona switched")
    },
  })
  const logout = useMutation({
    mutationFn: () => api.post("/api/logout"),
    onSuccess: () => {
      qc.clear()
      navigate("/login")
    },
  })

  if (!me) return null
  const pct = Math.min(100, (me.spend_today / me.daily_budget) * 100)

  return (
    <div className="min-h-svh">
      <header className="no-print sticky top-0 z-40 border-b bg-background/85 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-[1400px] items-center gap-6 px-6">
          <NavLink to="/queue" className="flex items-center gap-2 font-semibold">
            <span className="grid size-7 place-items-center rounded-md bg-primary text-[13px] font-bold text-primary-foreground">T</span>
            <span>Tarnfield <span className="font-normal text-muted-foreground">Triage</span></span>
          </NavLink>
          <nav className="flex items-center gap-1">
            {NAV.map((n) => (
              <NavLink
                key={n.to}
                to={n.to}
                className={({ isActive }) =>
                  cn("rounded-md px-3 py-1.5 text-sm text-muted-foreground transition-colors hover:bg-muted hover:text-foreground",
                    isActive && "bg-muted font-medium text-foreground")
                }
              >
                {n.label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            <Tooltip>
              <TooltipTrigger className="hidden items-center gap-2 rounded-md border bg-card px-2.5 py-1 text-xs text-muted-foreground lg:flex">
                <Sparkles className="size-3.5" />
                <span className="tabular">${me.spend_today.toFixed(2)} / ${me.daily_budget.toFixed(0)}</span>
                <span className="h-1.5 w-12 overflow-hidden rounded-full bg-muted">
                  <span className="block h-full rounded-full bg-primary/70" style={{ width: `${pct}%` }} />
                </span>
              </TooltipTrigger>
              <TooltipContent>
                Agent spend today ({me.model}). {me.runs_left} live runs left for you today.
                {!me.llm_enabled && " Live agent runs are switched off."}
              </TooltipContent>
            </Tooltip>

            <DropdownMenu>
              <DropdownMenuTrigger className="flex items-center gap-2.5 rounded-md px-2 py-1 text-left outline-none hover:bg-muted">
                <Avatar className="size-7"><AvatarFallback className="bg-primary/10 text-xs text-primary">{initials(me.acting.name)}</AvatarFallback></Avatar>
                <span className="hidden flex-col leading-tight md:flex">
                  <span className="text-sm font-medium">{me.acting.name}</span>
                  <span className="text-xs text-muted-foreground">
                    {me.is_reviewer ? "Reviewer as " : ""}{ROLE_LABEL[me.acting.role]}
                  </span>
                </span>
                <ChevronsUpDown className="size-3.5 text-muted-foreground" />
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-72">
                <DropdownMenuGroup>
                  <DropdownMenuLabel className="text-xs">
                    Signed in as {me.login.email}
                  </DropdownMenuLabel>
                </DropdownMenuGroup>
                {me.is_reviewer && (
                  <>
                    <DropdownMenuSeparator />
                    <DropdownMenuGroup>
                      <DropdownMenuLabel className="flex items-center gap-1.5 text-xs">
                        <ShieldCheck className="size-3.5" /> Act as (actions are attributed to you)
                      </DropdownMenuLabel>
                      <DropdownMenuRadioGroup value={me.acting.email} onValueChange={(v) => actAs.mutate(v as string)}>
                        {me.personas.map((p) => (
                          <DropdownMenuRadioItem key={p.email} value={p.email}>
                            <span className="flex flex-col">
                              <span>{p.name}</span>
                              <span className="text-xs text-muted-foreground">
                                {p.title}{p.authority_usd ? ` · up to $${p.authority_usd / 1e6}M` : ""}
                              </span>
                            </span>
                          </DropdownMenuRadioItem>
                        ))}
                      </DropdownMenuRadioGroup>
                    </DropdownMenuGroup>
                  </>
                )}
                <DropdownMenuSeparator />
                <DropdownMenuItem onClick={() => logout.mutate()}>
                  <LogOut /> Sign out
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-[1400px] px-6 py-8">
        <Outlet />
      </main>
    </div>
  )
}

export function PageHeader({ title, description, actions }: { title: React.ReactNode; description?: React.ReactNode; actions?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold">{title}</h1>
        {description && <p className="mt-1 text-sm text-muted-foreground">{description}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  )
}
