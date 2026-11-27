"""HTTP API. Run:  uvicorn eri.api.main:app --reload   (settings are read from .env)

POST /submit                  upload an image, get a report
GET  /reports/{id}            fetch a stored report
POST /reports/{id}/decision   reviewer confirms or rejects a candidate (audit-logged)

Auth for the prototype: each reviewer has an API key in ERI_REVIEWER_KEYS
("alice:key1,bob:key2"), sent as the X-API-Key header. Replace with real logins +
hashed credentials before any pilot (model card B5).
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from pydantic import BaseModel

from eri.config import load_env
from eri.matcher.archive import Archive
from eri.matcher.features import decode_bytes
from eri.matcher.match import match

load_env()

ARCHIVE_DIR = os.getenv("ERI_ARCHIVE", "data/archive")
UPLOADS = Path(os.getenv("ERI_UPLOADS", "data/uploads"))
MAX_BYTES = 15 * 1024 * 1024
UPLOADS.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Ẹ̀rí", description="Evidence for fact-checkers. A person decides.")
archive = Archive(ARCHIVE_DIR)
db = sqlite3.connect(Path(ARCHIVE_DIR) / "archive.db", check_same_thread=False)
db.executescript("""
CREATE TABLE IF NOT EXISTS reports (id TEXT PRIMARY KEY, reviewer TEXT, created_at TEXT, report TEXT);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY, at TEXT, reviewer TEXT, report_id TEXT,
    item_id INTEGER, decision TEXT, note TEXT);
""")

_KEYS = {k: name for name, k in
         (pair.split(":", 1) for pair in os.getenv("ERI_REVIEWER_KEYS", "").split(",") if ":" in pair)}


def reviewer(x_api_key: str | None = Header(None)) -> str:
    if not x_api_key:
        raise HTTPException(401, "Missing X-API-Key header")
    if x_api_key not in _KEYS:
        raise HTTPException(401, "Unknown API key")
    return _KEYS[x_api_key]


def _clean_id(rid: str) -> str:
    """Report ids are pasted by hand; ignore stray spaces around them."""
    return rid.strip()


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@app.post("/submit")
async def submit(file: UploadFile = File(...), who: str = Depends(reviewer)):
    raw = await file.read()
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, "File too large")
    try:
        img = decode_bytes(raw)
    except ValueError as e:
        raise HTTPException(415, str(e)) from e
    rid = uuid.uuid4().hex
    (UPLOADS / f"{rid}.bin").write_bytes(raw)        # deleted after 24h by eri.retention
    t = time.perf_counter()
    report = match(archive, img)
    report.update(id=rid, seconds=round(time.perf_counter() - t, 2), status="unconfirmed")
    db.execute("INSERT INTO reports VALUES (?,?,?,?)", (rid, who, _now(), json.dumps(report)))
    db.commit()
    return report


@app.get("/reports/{rid}")
def get_report(rid: str, who: str = Depends(reviewer)):
    rid = _clean_id(rid)
    row = db.execute("SELECT report FROM reports WHERE id=?", (rid,)).fetchone()
    if not row:
        raise HTTPException(404, "No such report")
    return json.loads(row[0])


class Decision(BaseModel):
    item_id: int
    decision: Literal["confirm", "reject"]
    note: str = ""


@app.post("/reports/{rid}/decision")
def decide(rid: str, d: Decision, who: str = Depends(reviewer)):
    rid = _clean_id(rid)
    row = db.execute("SELECT report FROM reports WHERE id=?", (rid,)).fetchone()
    if not row:
        raise HTTPException(404, "No such report")
    report = json.loads(row[0])
    if d.item_id not in [c["item_id"] for c in report["candidates"]]:
        raise HTTPException(400, "item_id is not a candidate in this report")
    db.execute("INSERT INTO audit_log (at, reviewer, report_id, item_id, decision, note) VALUES (?,?,?,?,?,?)",
               (_now(), who, rid, d.item_id, d.decision, d.note))
    report["status"] = "confirmed" if d.decision == "confirm" else "rejected"
    report["decided_by"] = who
    db.execute("UPDATE reports SET report=? WHERE id=?", (json.dumps(report), rid))
    db.commit()
    return {"ok": True, "status": report["status"], "decided_by": who}
