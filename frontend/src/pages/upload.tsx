import { useMutation, useQueryClient } from "@tanstack/react-query"
import { FileUp, X } from "lucide-react"
import { useRef, useState } from "react"
import { useNavigate } from "react-router-dom"
import { toast } from "sonner"

import { PageHeader, useMe } from "@/components/app-shell"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { api } from "@/lib/api"
import { cn } from "@/lib/utils"

export default function UploadPage() {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const { data: me } = useMe()
  const input = useRef<HTMLInputElement>(null)
  const [files, setFiles] = useState<File[]>([])
  const [over, setOver] = useState(false)
  const [broker, setBroker] = useState("")
  const [subject, setSubject] = useState("")
  const [note, setNote] = useState("")

  const upload = useMutation({
    mutationFn: () => {
      const fd = new FormData()
      fd.append("broker_email", broker)
      fd.append("subject", subject)
      fd.append("note", note)
      files.forEach((f) => fd.append("files", f))
      return api.post<{ id: string; started: boolean; warning: string | null }>("/api/upload", fd)
    },
    onSuccess: (r) => {
      if (r.warning) toast.warning(r.warning)
      else toast.success("Uploaded. Agents are running.")
      qc.invalidateQueries()
      navigate(`/submissions/${r.id}`)
    },
  })

  const add = (list: FileList | null) => list && setFiles((f) => [...f, ...Array.from(list)].slice(0, 6))

  return (
    <div className="mx-auto max-w-2xl">
      <PageHeader title="Upload a submission" description="For files that arrive outside the shared mailbox. The agents run as soon as you upload." />
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Broker documents</CardTitle>
          <CardDescription>PDF, XLSX, CSV or TXT. Up to 6 files, 10 MB each, 25 PDF pages. Use fictional data only.</CardDescription>
        </CardHeader>
        <CardContent>
          <form className="space-y-5" onSubmit={(e) => { e.preventDefault(); upload.mutate() }}>
            <div
              onClick={() => input.current?.click()}
              onDragOver={(e) => { e.preventDefault(); setOver(true) }}
              onDragLeave={() => setOver(false)}
              onDrop={(e) => { e.preventDefault(); setOver(false); add(e.dataTransfer.files) }}
              className={cn("flex cursor-pointer flex-col items-center gap-2 rounded-xl border-2 border-dashed px-6 py-10 text-center transition-colors hover:bg-muted/50",
                over && "border-primary bg-primary/5")}
            >
              <FileUp className="size-8 text-muted-foreground" />
              <div className="text-sm font-medium">Drop files here or click to choose</div>
              <div className="text-xs text-muted-foreground">Application, schedule of values, loss runs, covering note</div>
              <input ref={input} type="file" multiple hidden accept=".pdf,.xlsx,.csv,.txt" onChange={(e) => add(e.target.files)} />
            </div>
            {files.length > 0 && (
              <ul className="divide-y rounded-lg border">
                {files.map((f, i) => (
                  <li key={i} className="flex items-center justify-between px-3 py-2 text-sm">
                    <span>{f.name} <span className="text-xs text-muted-foreground">{(f.size / 1024).toFixed(0)} KB</span></span>
                    <Button type="button" variant="ghost" size="icon-sm" onClick={() => setFiles(files.filter((_, j) => j !== i))}><X /></Button>
                  </li>
                ))}
              </ul>
            )}
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5"><Label>Broker email</Label><Input value={broker} onChange={(e) => setBroker(e.target.value)} placeholder="broker@agency.example" /></div>
              <div className="space-y-1.5"><Label>Subject</Label><Input value={subject} onChange={(e) => setSubject(e.target.value)} placeholder="New submission: insured name" /></div>
            </div>
            <div className="space-y-1.5"><Label>Covering note (optional)</Label><Textarea value={note} onChange={(e) => setNote(e.target.value)} rows={4} /></div>
            <div className="flex items-center justify-between">
              <span className="text-xs text-muted-foreground">{me?.runs_left ?? 0} live runs left for you today.</span>
              <Button type="submit" disabled={files.length === 0 || upload.isPending || !me?.can_work}>Upload and run agents</Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  )
}
