import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom"
import { toast } from "sonner"

import { AppShell, useMe } from "@/components/app-shell"
import { Toaster } from "@/components/ui/sonner"
import { TooltipProvider } from "@/components/ui/tooltip"
import { ApiError } from "@/lib/api"
import Compliance from "@/pages/compliance"
import Dashboard from "@/pages/dashboard"
import Guide from "@/pages/guide"
import Login from "@/pages/login"
import Queue from "@/pages/queue"
import Record from "@/pages/record"
import Submission from "@/pages/submission"
import Upload from "@/pages/upload"
import "./index.css"

const unauthorized = (e: Error) => e instanceof ApiError && e.status === 401

const qc = new QueryClient({
  // A 401 on a page query means the session expired: drop cached "me" so RequireAuth sends us to /login.
  queryCache: new QueryCache({
    onError: (e, query) => {
      if (unauthorized(e) && query.queryKey[0] !== "me") qc.setQueryData(["me"], null)
    },
  }),
  mutationCache: new MutationCache({
    onError: (e) => {
      if (unauthorized(e)) location.assign("/login")
      else toast.error(e.message)
    },
  }),
  defaultOptions: { queries: { retry: (n, e) => !(e instanceof ApiError) && n < 2, refetchOnWindowFocus: false } },
})

function Home() {
  const { data: me, isLoading } = useMe()
  if (isLoading) return null
  if (!me) return <Navigate to="/login" replace />
  const role = me.acting.role
  return <Navigate to={role === "cuo" ? "/dashboard" : role === "compliance" ? "/compliance" : "/queue"} replace />
}

function RequireAuth() {
  const { data: me, isLoading } = useMe()
  if (isLoading) return null
  if (!me) return <Navigate to="/login" replace />
  return <AppShell />
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={qc}>
      <TooltipProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route path="/" element={<Home />} />
            <Route path="/submissions/:id/record" element={<Record />} />
            <Route element={<RequireAuth />}>
              <Route path="/queue" element={<Queue />} />
              <Route path="/upload" element={<Upload />} />
              <Route path="/submissions/:id" element={<Submission />} />
              <Route path="/dashboard" element={<Dashboard />} />
              <Route path="/compliance" element={<Compliance />} />
              <Route path="/guide" element={<Guide />} />
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
        <Toaster position="bottom-right" richColors />
      </TooltipProvider>
    </QueryClientProvider>
  </StrictMode>,
)
