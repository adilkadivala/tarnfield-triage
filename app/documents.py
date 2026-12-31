"""Turn submission files into Claude content blocks.

PDFs go to Claude as native document blocks (Claude reads text, tables and layout).
Spreadsheets are converted to a cell-referenced text grid so the agent can cite sheet and row.
Emails are parsed into a body and attachments.
"""

from __future__ import annotations

import base64
import csv
import email
import hashlib
import io
import mimetypes
from email import policy
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from pypdf import PdfReader

SUPPORTED = {".pdf", ".xlsx", ".csv", ".txt", ".eml"}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def file_meta(path: Path) -> dict[str, Any]:
    return {
        "filename": path.name,
        "path": str(path),
        "sha256": sha256_file(path),
        "media_type": mimetypes.guess_type(path.name)[0] or "application/octet-stream",
        "size": path.stat().st_size,
    }


def pdf_pages(path: Path) -> int:
    return len(PdfReader(str(path)).pages)


def xlsx_to_text(path: Path) -> str:
    wb = load_workbook(path, data_only=True, read_only=True)
    parts = []
    for ws in wb.worksheets:
        parts.append(f"### Sheet: {ws.title}")
        for i, row in enumerate(ws.iter_rows(values_only=True), start=1):
            if all(v in (None, "") for v in row):
                continue
            cells = ["" if v is None else str(v) for v in row]
            while cells and cells[-1] == "":
                cells.pop()
            parts.append(f"row {i}: " + " | ".join(cells))
    return "\n".join(parts)


def csv_to_text(path: Path) -> str:
    rows = list(csv.reader(io.StringIO(path.read_text(errors="replace"))))
    return "\n".join(f"row {i}: " + " | ".join(r) for i, r in enumerate(rows, start=1) if any(r))


def parse_eml(path: Path) -> dict[str, Any]:
    msg = email.message_from_bytes(path.read_bytes(), policy=policy.default)
    body_part = msg.get_body(preferencelist=("plain", "html"))
    body = body_part.get_content() if body_part else ""
    attachments = []
    for part in msg.iter_attachments():
        attachments.append({"filename": part.get_filename(), "data": part.get_payload(decode=True)})
    return {
        "from": str(msg.get("From", "")),
        "to": str(msg.get("To", "")),
        "subject": str(msg.get("Subject", "")),
        "date": str(msg.get("Date", "")),
        "body": body,
        "attachments": attachments,
    }


def content_blocks(files: list[dict[str, Any]], email_body: str | None) -> list[dict[str, Any]]:
    """Build the user-content list for the intake agent. Documents come before the instruction text."""
    blocks: list[dict[str, Any]] = []
    if email_body:
        blocks.append({"type": "text", "text": f'<document filename="covering_email.txt">\n{email_body}\n</document>'})
    for f in files:
        p = Path(f["path"])
        ext = p.suffix.lower()
        if ext == ".pdf":
            blocks.append({
                "type": "document",
                "title": p.name,
                "source": {"type": "base64", "media_type": "application/pdf",
                           "data": base64.standard_b64encode(p.read_bytes()).decode()},
            })
        elif ext == ".xlsx":
            blocks.append({"type": "text", "text": f'<document filename="{p.name}">\n{xlsx_to_text(p)}\n</document>'})
        elif ext == ".csv":
            blocks.append({"type": "text", "text": f'<document filename="{p.name}">\n{csv_to_text(p)}\n</document>'})
        elif ext == ".txt":
            blocks.append({"type": "text", "text": f'<document filename="{p.name}">\n{p.read_text(errors="replace")}\n</document>'})
    return blocks
