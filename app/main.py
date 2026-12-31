"""FastAPI web app: server-rendered pages (Jinja2 + HTMX)."""

from __future__ import annotations

import json
import logging
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app import appetite, audit, db, policy_system, service
from app.auth import CAN_DECIDE, CAN_WORK, COOKIE, PERSONAS, USERS, Session, check_password, make_cookie, read_session
from app.config import get_settings
from app.documents import SUPPORTED, file_meta, pdf_pages, xlsx_to_text, csv_to_text
from app.llm import runs_today, spend_today
from app.seed import seed_if_empty

logging.basicConfig(level=logging.INFO)
HERE = Path(__file__).parent


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    if s.secure_cookies and s.session_secret == "dev-only-change-me":
        raise RuntimeError("Set SESSION_SECRET before running with SECURE_COOKIES=true.")
    db.conn()
    # A pipeline that was running when the process stopped will never finish; mark it.
    for row in db.query("SELECT id FROM submissions WHERE status = 'processing'"):
        db.update_submission(row["id"], status="failed", run_progress="failed", error="Interrupted by a restart. Run again.")
    seed_if_empty()
    yield


app = FastAPI(title="Tarnfield Triage", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
templates = Jinja2Templates(directory=HERE / "templates")


# ---- template helpers -------------------------------------------------------

def money(v: Any) -> str:
    if v is None or v == "":
        return "—"
    try:
        v = float(v)
    except (TypeError, ValueError):
        return str(v)
    if abs(v) >= 1_000_000:
        return f"${v / 1_000_000:,.2f}M"
    return f"${v:,.0f}"


def ago(ts: str | None) -> str:
    if not ts:
        return "—"
    from datetime import UTC, datetime
    delta = datetime.now(UTC) - datetime.fromisoformat(ts)
    h = delta.total_seconds() / 3600
    if h < 1:
        return f"{int(delta.total_seconds() // 60)}m"
    if h < 48:
        return f"{h:.0f}h"
    return f"{h / 24:.0f}d"


STATUS_LABEL = {"inbox": "In inbox", "processing": "Agents working", "needs_info": "Needs info",
                "ready": "Ready for decision", "referred": "Referred", "decided": "Decided", "failed": "Failed"}

def num(v: Any) -> Any:
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


templates.env.filters["money"] = money
templates.env.filters["num"] = num
templates.env.filters["ago"] = ago
templates.env.filters["pretty"] = lambda v: json.dumps(v, indent=2, default=str)
templates.env.globals["STATUS_LABEL"] = STATUS_LABEL
templates.env.globals["USERS"] = USERS


def render(request: Request, name: str, session: Session | None, **ctx) -> HTMLResponse:
    s = get_settings()
    base = {
        "session": session, "personas": PERSONAS, "spend_today": spend_today(), "budget": s.daily_budget_usd,
        "runs_left": (s.runs_per_user_per_day - runs_today(session.login.email)) if session else 0,
        "can_work": bool(session and session.role in CAN_WORK),
        "can_decide": bool(session and session.role in CAN_DECIDE),
        "model": s.model, "flash": request.query_params.get("msg"), "error": request.query_params.get("err"),
    }
    return templates.TemplateResponse(request, name, {**base, **ctx})


def require_session(request: Request) -> Session:
    sess = read_session(request)
    if sess is None:
        raise HTTPException(status_code=303, headers={"Location": "/login"})
    return sess


def back(url: str, msg: str | None = None, err: str | None = None) -> RedirectResponse:
    from urllib.parse import urlencode
    q = {k: v for k, v in (("msg", msg), ("err", err)) if v}
    return RedirectResponse(url + (("?" + urlencode(q)) if q else ""), status_code=303)


HOME = {"assistant": "/queue", "underwriter": "/queue", "senior_underwriter": "/queue",
        "cuo": "/dashboard", "compliance": "/compliance"}


# ---- auth -------------------------------------------------------------------

@app.get("/health")
def health():
    return {"ok": True}


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    sess = read_session(request)
    if not sess:
        return RedirectResponse("/login", status_code=303)
    return RedirectResponse(HOME.get(sess.role, "/queue"), status_code=303)


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return render(request, "login.html", None)


@app.post("/login")
def login(request: Request, email: str = Form(...), password: str = Form(...)):
    user = check_password(email, password)
    if not user:
        return back("/login", err="Email or password not recognised.")
    acting = USERS["elena.ortiz@tarnfield.example"] if user.role == "reviewer" else user
    resp = RedirectResponse(HOME.get(acting.role, "/queue"), status_code=303)
    resp.set_cookie(COOKIE, make_cookie(user, acting), httponly=True, samesite="lax",
                    secure=get_settings().secure_cookies, max_age=60 * 60 * 12)
    return resp


@app.post("/logout")
def logout():
    resp = RedirectResponse("/login", status_code=303)
    resp.delete_cookie(COOKIE)
    return resp


@app.post("/act-as")
def act_as(request: Request, email: str = Form(...)):
    sess = require_session(request)
    target = USERS.get(email)
    if not sess.is_reviewer or not target or target.role == "reviewer":
        raise HTTPException(403)
    referer = request.headers.get("referer") or HOME.get(target.role, "/queue")
    resp = RedirectResponse(referer, status_code=303)
    resp.set_cookie(COOKIE, make_cookie(sess.login, target), httponly=True, samesite="lax",
                    secure=get_settings().secure_cookies, max_age=60 * 60 * 12)
    return resp


# ---- queue and inbox --------------------------------------------------------

@app.get("/queue", response_class=HTMLResponse)
def queue(request: Request, tab: str = "open"):
    sess = require_session(request)
    subs = sorted(db.list_submissions(), key=service.queue_sort_key)
    for s in subs:
        s["tiv"] = appetite.total_tiv(s["extracted"]) if s.get("extracted") else None
    tabs = {
        "open": [s for s in subs if s["status"] in ("ready", "needs_info", "referred", "processing", "failed")],
        "mine": [s for s in subs if s["status"] == "referred" and sess.role == "senior_underwriter"]
                or [s for s in subs if s["status"] == "ready"],
        "decided": [s for s in subs if s["status"] == "decided"],
        "all": subs,
    }
    rows = tabs.get(tab, tabs["open"])
    counts = {k: len(v) for k, v in tabs.items()}
    return render(request, "queue.html", sess, rows=rows, tab=tab, counts=counts,
                  inbox_count=sum(1 for s in subs if s["status"] == "inbox"))


@app.get("/inbox", response_class=HTMLResponse)
def inbox(request: Request):
    sess = require_session(request)
    subs = db.list_submissions()
    return render(request, "inbox.html", sess, rows=subs)


# ---- submission workspace -----------------------------------------------

def _load(sub_id: str) -> dict[str, Any]:
    sub = db.get_submission(sub_id)
    if not sub:
        raise HTTPException(404)
    return sub


@app.get("/submissions/{sub_id}", response_class=HTMLResponse)
def submission(request: Request, sub_id: str, tab: str = "summary"):
    sess = require_session(request)
    sub = _load(sub_id)
    findings = (sub.get("appetite") or {}).get("findings", [])
    def rank(f):  # breached DECLINE rules first, then REFER, then unknowns; informational rules after
        if f["status"] == "FAIL" and f["outcome"] in ("DECLINE", "REFER"):
            return 0 if f["outcome"] == "DECLINE" else 1
        return {"UNKNOWN": 2, "FAIL": 3, "PASS": 4, "NOT_APPLICABLE": 5}.get(f["status"], 9)
    findings = sorted(findings, key=lambda f: (rank(f), f["rule_id"]))
    outbox = [dict(r) for r in db.query("SELECT * FROM outbox WHERE submission_id = ? ORDER BY id", (sub_id,))]
    events = audit.events_for(sub_id)
    tiv = appetite.total_tiv(sub.get("extracted") or {})
    return render(request, "submission.html", sess, sub=sub, tab=tab, findings=findings, outbox=outbox,
                  events=events, tiv=tiv, rules=appetite.rules_by_id(), pas_records=policy_system.records_for(sub_id),
                  agent_events=[e for e in events if e["event_type"] == "agent_output"],
                  guide_version=appetite.load_guide()["version"])


@app.get("/submissions/{sub_id}/progress", response_class=HTMLResponse)
def progress(request: Request, sub_id: str):
    sess = require_session(request)
    sub = _load(sub_id)
    resp = render(request, "_progress.html", sess, sub=sub)
    if sub["status"] != "processing":
        resp.headers["HX-Refresh"] = "true"
    return resp


@app.get("/submissions/{sub_id}/files/{filename}")
def get_file(request: Request, sub_id: str, filename: str, view: int = 0):
    require_session(request)
    sub = _load(sub_id)
    f = next((f for f in sub["files"] if f["filename"] == filename), None)
    if not f:
        raise HTTPException(404)
    p = Path(f["path"])
    if view and p.suffix.lower() in (".xlsx", ".csv"):
        text = xlsx_to_text(p) if p.suffix.lower() == ".xlsx" else csv_to_text(p)
        return Response(text, media_type="text/plain; charset=utf-8")
    return FileResponse(p, media_type=f["media_type"], filename=filename,
                        content_disposition_type="inline" if p.suffix.lower() == ".pdf" else "attachment")


@app.post("/submissions/{sub_id}/triage")
def triage(request: Request, sub_id: str, reassess: int = Form(0)):
    sess = require_session(request)
    try:
        service.start_triage(sess, sub_id, reassess=bool(reassess))
    except service.ActionError as e:
        return back(f"/submissions/{sub_id}", err=str(e))
    return back(f"/submissions/{sub_id}")


@app.post("/submissions/{sub_id}/fields")
async def edit_fields(request: Request, sub_id: str):
    sess = require_session(request)
    form = dict(await request.form())
    note = str(form.pop("note", ""))
    rerun = form.pop("rerun", None)
    try:
        changes = service.edit_fields(sess, sub_id, {k: str(v) for k, v in form.items()}, note)
        if rerun:
            service.start_triage(sess, sub_id, reassess=True)
            return back(f"/submissions/{sub_id}", msg=f"Saved {len(changes)} change(s). Re-running checks.")
    except service.ActionError as e:
        return back(f"/submissions/{sub_id}?tab=data", err=str(e))
    return back(f"/submissions/{sub_id}?tab=data", msg=f"Saved {len(changes)} change(s).")


@app.post("/submissions/{sub_id}/broker-request")
def send_broker_request(request: Request, sub_id: str, to_addr: str = Form(...), subject: str = Form(...),
                        body: str = Form(...)):
    sess = require_session(request)
    try:
        service.send_broker_request(sess, sub_id, to_addr, subject, body)
    except service.ActionError as e:
        return back(f"/submissions/{sub_id}?tab=completeness", err=str(e))
    return back(f"/submissions/{sub_id}?tab=completeness", msg="Request sent to the broker (stand-in outbox).")


@app.post("/submissions/{sub_id}/decision")
def decide(request: Request, sub_id: str, decision: str = Form(...), reason: str = Form(...)):
    sess = require_session(request)
    try:
        service.record_decision(sess, sub_id, decision, reason)
    except service.ActionError as e:
        return back(f"/submissions/{sub_id}", err=str(e))
    return back(f"/submissions/{sub_id}", msg=f"{decision.title()} recorded.")


@app.post("/submissions/{sub_id}/policy-system")
def push_pas(request: Request, sub_id: str):
    sess = require_session(request)
    try:
        rec = service.push_to_policy_system(sess, sub_id)
    except service.ActionError as e:
        return back(f"/submissions/{sub_id}", err=str(e))
    return back(f"/submissions/{sub_id}", msg=f"Policy system updated ({rec['pas_reference']}).")


# ---- audit ------------------------------------------------------------------

@app.get("/submissions/{sub_id}/audit", response_class=HTMLResponse)
def submission_audit(request: Request, sub_id: str):
    sess = require_session(request)
    sub = _load(sub_id)
    return render(request, "audit.html", sess, sub=sub, events=audit.events_for(sub_id), chain=audit.verify_chain())


@app.get("/submissions/{sub_id}/record.json")
def export_json(request: Request, sub_id: str):
    sess = require_session(request)
    _load(sub_id)
    rec = audit.export_record(sub_id)
    audit.record(sub_id, sess.actor_label, sess.role, "record_exported", {"format": "json"})
    return JSONResponse(rec, headers={"Content-Disposition": f'attachment; filename="{sub_id}-decision-record.json"'})


@app.get("/submissions/{sub_id}/record", response_class=HTMLResponse)
def export_print(request: Request, sub_id: str):
    sess = require_session(request)
    sub = _load(sub_id)
    rec = audit.export_record(sub_id)
    return render(request, "record.html", sess, sub=sub, rec=rec)


@app.get("/compliance", response_class=HTMLResponse)
def compliance(request: Request):
    sess = require_session(request)
    subs = db.list_submissions()
    events = audit.all_events(300)
    overrides = [e for e in events if e["event_type"] == "decision_recorded" and not e["payload"].get("agrees_with_agent")]
    return render(request, "compliance.html", sess, subs=subs, events=events, chain=audit.verify_chain(),
                  overrides=overrides)


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request):
    sess = require_session(request)
    return render(request, "dashboard.html", sess, d=service.dashboard())


@app.get("/guide", response_class=HTMLResponse)
def guide(request: Request):
    sess = require_session(request)
    return render(request, "guide.html", sess, g=appetite.load_guide())


# ---- upload -------------------------------------------------------------

@app.get("/upload", response_class=HTMLResponse)
def upload_page(request: Request):
    sess = require_session(request)
    return render(request, "upload.html", sess)


@app.post("/upload")
async def upload(request: Request, broker_email: str = Form(""), subject: str = Form(""), note: str = Form(""),
                 files: list[UploadFile] = File(...)):
    sess = require_session(request)
    s = get_settings()
    if sess.role not in CAN_WORK:
        return back("/upload", err="Only assistants and underwriters can submit files.")
    files = [f for f in files if f.filename]
    if not files:
        return back("/upload", err="Choose at least one file.")
    if len(files) > s.max_upload_files:
        return back("/upload", err=f"At most {s.max_upload_files} files.")
    n = db.query_one("SELECT COUNT(*) AS n FROM submissions WHERE source = 'upload'")["n"]
    sub_id = f"SUB-U{n + 1:04d}"
    dest = Path(s.uploads_dir) / sub_id
    dest.mkdir(parents=True, exist_ok=True)
    metas = []
    for f in files:
        name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(f.filename).name)[:80]
        if Path(name).suffix.lower() not in SUPPORTED - {".eml"}:
            return back("/upload", err=f"{name}: only PDF, XLSX, CSV and TXT files.")
        data = await f.read()
        if len(data) > s.max_upload_mb * 1024 * 1024:
            return back("/upload", err=f"{name} is larger than {s.max_upload_mb} MB.")
        p = dest / name
        p.write_bytes(data)
        if p.suffix.lower() == ".pdf":
            try:
                if pdf_pages(p) > s.max_pdf_pages:
                    return back("/upload", err=f"{name} has more than {s.max_pdf_pages} pages.")
            except Exception:
                return back("/upload", err=f"{name} is not a readable PDF.")
        metas.append(file_meta(p))
    db.insert_submission(id=sub_id, received_at=db.now_iso(), broker_email=broker_email[:200],
                         subject=(subject or "Uploaded submission")[:200], status="inbox", source="upload",
                         files_json=metas, email_body=note[:5000] or None)
    audit.record(sub_id, sess.actor_label, sess.role, "submission_uploaded",
                 {"files": [{"filename": m["filename"], "sha256": m["sha256"], "size": m["size"]} for m in metas]})
    try:
        service.start_triage(sess, sub_id)
    except service.ActionError as e:
        return back(f"/submissions/{sub_id}", err=f"Saved, but the agents did not run: {e}")
    return back(f"/submissions/{sub_id}")
