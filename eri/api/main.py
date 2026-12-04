"""HTTP API. Run:  uvicorn eri.api.main:app --reload   (settings are read from .env)

POST /submit                  upload an image, get a report
GET  /reports/{id}            fetch a stored report
POST /reports/{id}/decision   reviewer confirms or rejects a candidate (audit-logged). One decision
                              per report. "confirm" also adds the submitted image to the archive
                              under the reviewer's name (the learn step), logged as `archive_add`;
                              "reject" adds nothing.
GET  /items/{id}/thumbnail    small JPEG preview of an archive item, for the side-by-side view
POST /claims/match            match a caption or claim text against the known claims (eri.claims). The text
                              is kept in uploads/<id>.txt, so it is deleted after 24 hours like images; the
                              stored report holds only the candidates. Decisions on claim reports are not
                              built yet.

Auth for the prototype: each reviewer has an API key in ERI_REVIEWER_KEYS
("alice:key1,bob:key2"), sent as the X-API-Key header. Replace with real logins +
hashed credentials before any pilot (model card B5).
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from eri.claims.match import MAX_CHARS, ClaimMatcher, default_matcher
from eri.config import load_env
from eri.matcher.archive import Archive
from eri.matcher.features import decode_bytes, load_image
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

_DECIDE_LOCK = threading.Lock()   # one decision per report, even when two arrive at once
_CLAIMS_LOCK = threading.Lock()
_claims: ClaimMatcher | None = None   # built on the first claim request (loads the model once)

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


def _upload_path(rid: str) -> Path | None:
    """The stored upload, also when a reviewer has moved it into saved/ (eri.retention keeps those)."""
    for p in (UPLOADS / f"{rid}.bin", UPLOADS / "saved" / f"{rid}.bin"):
        if p.is_file():
            return p
    return None


def _audit(who: str, rid: str, item_id: int, decision: str, note: str) -> None:
    db.execute("INSERT INTO audit_log (at, reviewer, report_id, item_id, decision, note) VALUES (?,?,?,?,?,?)",
               (_now(), who, rid, item_id, decision, note))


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
    with _DECIDE_LOCK:
        return _decide(_clean_id(rid), d, who)


def _decide(rid: str, d: Decision, who: str) -> dict:
    row = db.execute("SELECT report FROM reports WHERE id=?", (rid,)).fetchone()
    if not row:
        raise HTTPException(404, "No such report")
    report = json.loads(row[0])
    if report.get("kind") == "claim":
        raise HTTPException(400, "Decisions on claim reports are not built yet; nothing was recorded.")
    if report.get("status", "unconfirmed") != "unconfirmed":
        raise HTTPException(409, f"Report already {report['status']} by {report.get('decided_by')}")
    cand = next((c for c in report["candidates"] if c["item_id"] == d.item_id), None)
    if cand is None:
        raise HTTPException(400, "item_id is not a candidate in this report")

    added = None
    if d.decision == "confirm":
        # Learn step: the submitted image joins the archive under the reviewer's name, with the
        # confirmed candidate's source details. Nothing is added on reject.
        up = _upload_path(rid)
        if up is None:
            raise HTTPException(410, "The upload for this report was deleted (24-hour limit); "
                                     "nothing was recorded. Submit the image again to decide.")
        try:
            img = load_image(up)
        except ValueError as e:
            raise HTTPException(410, "The stored upload could not be read; nothing was recorded.") from e
        meta = {k: cand["meta"].get(k, "") for k in ("source_url", "outlet", "published", "title", "description")}
        added = archive.add_item(img, meta, reviewer=who)

    _audit(who, rid, d.item_id, d.decision, d.note)
    if added is not None:
        _audit(who, rid, added, "archive_add",
               f"submitted image added as item {added}; confirmed as matching item {d.item_id}")
    report["status"] = "confirmed" if d.decision == "confirm" else "rejected"
    report["decided_by"] = who
    if added is not None:
        report["added_item_id"] = added
    db.execute("UPDATE reports SET report=? WHERE id=?", (json.dumps(report), rid))
    db.commit()
    return {"ok": True, "status": report["status"], "decided_by": who, "added_item_id": added}


@app.get("/items/{item_id}/thumbnail")
def thumbnail(item_id: int, who: str = Depends(reviewer)):
    p = archive.thumbnail_path(item_id)
    if not p.is_file():
        raise HTTPException(404, "No thumbnail for this item (run: python -m eri.cli thumbs)")
    return FileResponse(p, media_type="image/jpeg")


class ClaimText(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_CHARS)


def claims_matcher() -> ClaimMatcher:
    global _claims
    with _CLAIMS_LOCK:
        if _claims is None:
            _claims = default_matcher()
        return _claims


@app.post("/claims/match")
def claims_match(body: ClaimText, who: str = Depends(reviewer)):
    text = body.text.strip()
    if not text:
        raise HTTPException(422, "Empty text")
    rid = uuid.uuid4().hex
    (UPLOADS / f"{rid}.txt").write_text(text, encoding="utf-8")   # deleted after 24h by eri.retention
    t = time.perf_counter()
    report = claims_matcher().match(text)
    report.update(id=rid, seconds=round(time.perf_counter() - t, 2), status="unconfirmed")
    db.execute("INSERT INTO reports VALUES (?,?,?,?)", (rid, who, _now(), json.dumps(report)))
    db.commit()
    return report
