"""FastAPI app: JSON API under /api, plus the built React single-page app (frontend/ -> app/static/dist)."""

from __future__ import annotations

import logging
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import appetite, audit, db, policy_system, service
from app.auth import CAN_DECIDE, CAN_WORK, COOKIE, PERSONAS, USERS, Session, check_password, make_cookie, read_session
from app.config import get_settings
from app.documents import SUPPORTED, csv_to_text, file_meta, pdf_pages, xlsx_to_text
from app.llm import runs_today, spend_today
from app.seed import seed_if_empty

logging.basicConfig(level=logging.INFO)
HERE = Path(__file__).parent
DIST = HERE / "static" / "dist"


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


@app.exception_handler(service.ActionError)
async def action_error(_: Request, exc: service.ActionError):
    return JSONResponse({"detail": str(exc)}, status_code=400)


# ---- auth -------------------------------------------------------------------

def current(request: Request) -> Session:
    sess = read_session(request)
    if sess is None:
        raise HTTPException(401, "Sign in first.")
    return sess


def _user(u) -> dict[str, Any]:
    return {"email": u.email, "name": u.name, "role": u.role, "title": u.title, "authority_usd": u.authority_usd}


def _set_cookie(resp: Response, login, acting) -> None:
    resp.set_cookie(COOKIE, make_cookie(login, acting), httponly=True, samesite="lax",
                    secure=get_settings().secure_cookies, max_age=60 * 60 * 12)


class LoginIn(BaseModel):
    email: str
    password: str


class ActAsIn(BaseModel):
    email: str


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/api/personas")
def personas():
    return {"personas": [_user(u) for u in USERS.values()]}


@app.post("/api/login")
def login(body: LoginIn, response: Response):
    user = check_password(body.email, body.password)
    if not user:
        raise HTTPException(401, "Email or password not recognised.")
    acting = USERS["elena.ortiz@tarnfield.example"] if user.role == "reviewer" else user
    _set_cookie(response, user, acting)
    return {"ok": True}


@app.post("/api/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE)
    return {"ok": True}


@app.post("/api/act-as")
def act_as(body: ActAsIn, response: Response, sess: Session = Depends(current)):
    target = USERS.get(body.email)
    if not sess.is_reviewer or not target or target.role == "reviewer":
        raise HTTPException(403, "Only the reviewer account can switch persona.")
    _set_cookie(response, sess.login, target)
    return {"ok": True}


@app.get("/api/me")
def me(sess: Session = Depends(current)):
    s = get_settings()
    return {
        "login": _user(sess.login), "acting": _user(sess.acting), "is_reviewer": sess.is_reviewer,
        "can_work": sess.role in CAN_WORK, "can_decide": sess.role in CAN_DECIDE,
        "personas": [_user(u) for u in PERSONAS],
        "spend_today": spend_today(), "daily_budget": s.daily_budget_usd,
        "runs_left": max(0, s.runs_per_user_per_day - runs_today(sess.login.email)),
        "model": s.model, "llm_enabled": s.llm_enabled,
    }


# ---- submissions --------------------------------------------------------

def _load(sub_id: str) -> dict[str, Any]:
    sub = db.get_submission(sub_id)
    if not sub:
        raise HTTPException(404, "Submission not found.")
    return sub


def _blocking(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [f for f in findings if f["status"] == "FAIL" and f["outcome"] in ("DECLINE", "REFER")]


def _summary(s: dict[str, Any]) -> dict[str, Any]:
    ext = s.get("extracted") or {}
    risk = s.get("risk") or {}
    findings = (s.get("appetite") or {}).get("findings", [])
    return {
        "id": s["id"], "subject": s["subject"], "insured_name": s["insured_name"], "status": s["status"],
        "received_at": s["received_at"], "broker_email": s["broker_email"], "source": s["source"],
        "broker_agency": (ext.get("broker") or {}).get("agency_name"),
        "business_description": ext.get("business_description"),
        "tiv": appetite.total_tiv(ext) if ext else None,
        "recommendation": risk.get("recommendation"), "confidence": risk.get("confidence"),
        "blocking_rules": [{"rule_id": f["rule_id"], "outcome": f["outcome"]} for f in _blocking(findings)],
        "decision": s["decision"], "decided_by": s["decided_by"], "decided_at": s["decided_at"],
        "decision_reason": s["decision_reason"], "files": [f["filename"] for f in s["files"]],
        "missing_required": (s.get("completeness") or {}).get("required_count"),
        "first_response_at": s.get("first_response_at"),
    }


@app.get("/api/submissions")
def submissions(_: Session = Depends(current)):
    subs = sorted(db.list_submissions(), key=service.queue_sort_key)
    return {"submissions": [_summary(s) for s in subs]}


def _rank(f: dict[str, Any]) -> int:
    """Breached DECLINE rules first, then REFER, then unknowns; informational rules after."""
    if f["status"] == "FAIL" and f["outcome"] in ("DECLINE", "REFER"):
        return 0 if f["outcome"] == "DECLINE" else 1
    return {"UNKNOWN": 2, "FAIL": 3, "PASS": 4, "NOT_APPLICABLE": 5}.get(f["status"], 9)


@app.get("/api/submissions/{sub_id}")
def submission(sub_id: str, _: Session = Depends(current)):
    sub = _load(sub_id)
    ap = sub.get("appetite") or {}
    findings = sorted(ap.get("findings", []), key=lambda f: (_rank(f), f["rule_id"]))
    events = audit.events_for(sub_id)
    agent_runs = []
    for e in events:
        if e["event_type"] == "agent_output":
            m = e["payload"]["meta"]
            agent_runs.append({**m, "ts": e["payload"].get("originally_recorded_at") or e["ts"],
                               "precomputed": bool(e["payload"].get("precomputed"))})
    outbox = [dict(r) for r in db.query("SELECT * FROM outbox WHERE submission_id = ? ORDER BY id", (sub_id,))]
    return {
        **_summary(sub),
        "email_body": sub["email_body"], "files_meta": [{k: f[k] for k in ("filename", "sha256", "size", "media_type")}
                                                        for f in sub["files"]],
        "extracted": sub["extracted"], "completeness": sub["completeness"], "pas": sub["pas"],
        "appetite": {**ap, "findings": findings} if ap else None, "risk": sub["risk"],
        "broker_request": sub["broker_request"], "error": sub["error"], "run_progress": sub["run_progress"],
        "outbox": outbox, "agent_runs": agent_runs, "policy_records": policy_system.records_for(sub_id),
        "guide_version": appetite.load_guide()["version"], "assigned_to": sub["assigned_to"],
    }


@app.get("/api/submissions/{sub_id}/progress")
def progress(sub_id: str, _: Session = Depends(current)):
    sub = _load(sub_id)
    return {"status": sub["status"], "run_progress": sub["run_progress"], "error": sub["error"]}


class TriageIn(BaseModel):
    reassess: bool = False


@app.post("/api/submissions/{sub_id}/triage")
def triage(sub_id: str, body: TriageIn, sess: Session = Depends(current)):
    service.start_triage(sess, sub_id, reassess=body.reassess)
    return {"ok": True}


class FieldsIn(BaseModel):
    changes: dict[str, str]
    note: str
    rerun: bool = True


@app.post("/api/submissions/{sub_id}/fields")
def edit_fields(sub_id: str, body: FieldsIn, sess: Session = Depends(current)):
    changes = service.edit_fields(sess, sub_id, body.changes, body.note)
    if body.rerun:
        service.start_triage(sess, sub_id, reassess=True)
    return {"changes": changes, "rerun": body.rerun}


class BrokerIn(BaseModel):
    to_addr: str
    subject: str
    body: str


@app.post("/api/submissions/{sub_id}/broker-request")
def broker_request(sub_id: str, body: BrokerIn, sess: Session = Depends(current)):
    service.send_broker_request(sess, sub_id, body.to_addr, body.subject, body.body)
    return {"ok": True}


class DecisionIn(BaseModel):
    decision: str
    reason: str


@app.post("/api/submissions/{sub_id}/decision")
def decide(sub_id: str, body: DecisionIn, sess: Session = Depends(current)):
    service.record_decision(sess, sub_id, body.decision, body.reason)
    return {"ok": True}


@app.post("/api/submissions/{sub_id}/policy-system")
def push_pas(sub_id: str, sess: Session = Depends(current)):
    return service.push_to_policy_system(sess, sub_id)


# ---- audit ------------------------------------------------------------------

@app.get("/api/submissions/{sub_id}/audit")
def submission_audit(sub_id: str, _: Session = Depends(current)):
    _load(sub_id)
    return {"events": audit.events_for(sub_id), "chain": audit.verify_chain()}


@app.get("/api/submissions/{sub_id}/record.json")
def export_json(sub_id: str, sess: Session = Depends(current)):
    _load(sub_id)
    rec = audit.export_record(sub_id)
    audit.record(sub_id, sess.actor_label, sess.role, "record_exported", {"format": "json"})
    return JSONResponse(rec, headers={"Content-Disposition": f'attachment; filename="{sub_id}-decision-record.json"'})


@app.get("/api/submissions/{sub_id}/record")
def record_view(sub_id: str, _: Session = Depends(current)):
    _load(sub_id)
    return audit.export_record(sub_id)


@app.get("/api/compliance")
def compliance(_: Session = Depends(current)):
    events = audit.all_events(300)
    overrides = [e for e in events if e["event_type"] == "decision_recorded" and not e["payload"].get("agrees_with_agent")]
    return {"chain": audit.verify_chain(), "records": [_summary(s) for s in db.list_submissions()],
            "events": events[:100], "overrides": overrides}


@app.get("/api/dashboard")
def dashboard(_: Session = Depends(current)):
    d = service.dashboard()
    d["overrides"] = [_summary(s) | {"agent": (s.get("risk") or {}).get("recommendation")} for s in d["overrides"]]
    d["referrals"] = [_summary(s) for s in d["referrals"]]
    d["rule_hits"] = [{"rule": name, "count": n} for name, n in d["rule_hits"]]
    return d


@app.get("/api/guide")
def guide(_: Session = Depends(current)):
    return appetite.load_guide()


# ---- files and upload -------------------------------------------------------

@app.get("/files/{sub_id}/{filename}")
def get_file(sub_id: str, filename: str, view: int = 0, _: Session = Depends(current)):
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


@app.post("/api/upload")
async def upload(broker_email: str = Form(""), subject: str = Form(""), note: str = Form(""),
                 files: list[UploadFile] = File(...), sess: Session = Depends(current)):
    s = get_settings()
    if sess.role not in CAN_WORK:
        raise service.ActionError("Only assistants and underwriters can submit files.")
    files = [f for f in files if f.filename]
    if not files:
        raise service.ActionError("Choose at least one file.")
    if len(files) > s.max_upload_files:
        raise service.ActionError(f"At most {s.max_upload_files} files.")
    n = db.query_one("SELECT COUNT(*) AS n FROM submissions WHERE source = 'upload'")["n"]
    sub_id = f"SUB-U{n + 1:04d}"
    dest = Path(s.uploads_dir) / sub_id
    dest.mkdir(parents=True, exist_ok=True)
    metas = []
    for f in files:
        name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(f.filename).name)[:80]
        if Path(name).suffix.lower() not in SUPPORTED - {".eml"}:
            raise service.ActionError(f"{name}: only PDF, XLSX, CSV and TXT files.")
        data = await f.read()
        if len(data) > s.max_upload_mb * 1024 * 1024:
            raise service.ActionError(f"{name} is larger than {s.max_upload_mb} MB.")
        p = dest / name
        p.write_bytes(data)
        if p.suffix.lower() == ".pdf":
            try:
                pages = pdf_pages(p)
            except Exception as e:
                raise service.ActionError(f"{name} is not a readable PDF.") from e
            if pages > s.max_pdf_pages:
                raise service.ActionError(f"{name} has more than {s.max_pdf_pages} pages.")
        metas.append(file_meta(p))
    db.insert_submission(id=sub_id, received_at=db.now_iso(), broker_email=broker_email[:200],
                         subject=(subject or "Uploaded submission")[:200], status="inbox", source="upload",
                         files_json=metas, email_body=note[:5000] or None)
    audit.record(sub_id, sess.actor_label, sess.role, "submission_uploaded",
                 {"files": [{"filename": m["filename"], "sha256": m["sha256"], "size": m["size"]} for m in metas]})
    started, warning = True, None
    try:
        service.start_triage(sess, sub_id)
    except service.ActionError as e:
        started, warning = False, f"Saved, but the agents did not run: {e}"
    return {"id": sub_id, "started": started, "warning": warning}


# ---- single-page app ------------------------------------------------------

if (DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    if path.startswith(("api/", "files/")):
        raise HTTPException(404)
    candidate = DIST / path
    if path and candidate.is_file() and DIST in candidate.resolve().parents:
        return FileResponse(candidate)
    index = DIST / "index.html"
    if not index.exists():
        return Response("Frontend not built. Run: cd frontend && npm install && npm run build", media_type="text/plain")
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
