"""HTTP API. Run:  uvicorn eri.api.main:app --reload   (settings are read from .env)

POST /submit                  upload an image, get a report
GET  /reports/{id}            fetch a stored report
POST /reports/{id}/decision   the reviewer who submitted the report confirms or rejects a candidate
                              (audit-logged; anyone else gets 403). One decision per report. Image
                              reports name the candidate by `item_id`: "confirm" also adds the submitted
                              image to the archive under the reviewer's name (the learn step), logged as
                              `archive_add`; "reject" adds nothing. Claim reports name it by `family_id`:
                              the decision is logged and nothing is added to the known claims.
GET  /items/{id}/thumbnail    small JPEG preview of an archive item, for the side-by-side view
POST /claims/match            match a caption or claim text against the known claims (eri.claims). The text
                              is kept in uploads/<id>.txt, so it is deleted after 24 hours like images; the
                              stored report holds only the candidates.
GET  /app/...                 the web review screen for signed-in reviewers (eri.web, docs/FRONTEND_BRIEF.md)
GET  /me/settings             the calling reviewer's settings ({"language": "en" | "pcm"})
PUT  /me/settings             change them. Stored against the reviewer name only, never a Telegram profile.

Auth for the prototype: each reviewer has an API key in ERI_REVIEWER_KEYS
("alice:key1,bob:key2"), sent as the X-API-Key header. Replace with real logins +
hashed credentials before any pilot (model card B5).
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO, Literal

import cv2
import numpy as np
from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from eri import guests, retention
from eri.claims.match import MAX_CHARS, ClaimMatcher, default_matcher
from eri.config import load_env
from eri.db import ThreadDB
from eri.limits import BodyLimit, Window
from eri.matcher.archive import Archive
from eri.matcher.features import TooManyPixels, decode_bytes, load_image
from eri.matcher.match import match

load_env()

ARCHIVE_DIR = os.getenv("ERI_ARCHIVE", "data/archive")
UPLOADS = Path(os.getenv("ERI_UPLOADS", "data/uploads"))
MAX_BYTES = 15 * 1024 * 1024
UPLOADS.mkdir(parents=True, exist_ok=True)

# Limits (eri.limits). Generous per address, because many judges may share one Wi-Fi.
MAX_IN_LINE = 8                             # photo searches running or waiting; they run one at a time
GUEST_CHECKS = Window(12, 60)               # per guest
GUEST_CHECKS_ADDRESS = Window(120, 60)      # guests behind one address
GUEST_CHECKS_ALL = Window(600, 3600)        # all guests: caps what a day of uploads can fill
GUEST_STARTS = Window(60, 600)              # new guests per address
WRONG_KEYS = Window(10, 600)                # per address
GUEST_COPY_SIDE = 1000
if os.getenv("ERI_CV_THREADS", "").isdigit():       # on a small server several threads only get in each other's way
    cv2.setNumThreads(int(os.environ["ERI_CV_THREADS"]))
_LINE = threading.BoundedSemaphore(MAX_IN_LINE)
_SAMPLE_RESULTS: dict[str, str] = {}        # sample photo -> its result
_ONE_PHOTO = threading.Lock()               # one photo open in memory at a time


@asynccontextmanager
async def _lifespan(_: FastAPI) -> AsyncIterator[None]:
    """With guest access on, the app deletes old uploads and guest reports itself."""
    stop = threading.Event()
    if guests_on():
        threading.Thread(target=_get_ready, args=(stop,), daemon=True).start()
        threading.Thread(target=retention.keep_clean, args=(Path(ARCHIVE_DIR) / "archive.db", UPLOADS, stop),
                         daemon=True).start()
    elif guests.wanted():
        logging.getLogger("eri").warning("ERI_GUESTS is set but this is not the sample archive: guest access stays off")
    yield
    stop.set()


app = FastAPI(title="Ẹ̀rí", description="Evidence for fact-checkers. A person decides.", lifespan=_lifespan)
app.add_middleware(BodyLimit, max_bytes=40 * 1024 * 1024)      # submit_file then applies MAX_BYTES
archive = Archive(ARCHIVE_DIR)
db = ThreadDB(Path(ARCHIVE_DIR) / "archive.db")
db.executescript("""
CREATE TABLE IF NOT EXISTS reports (id TEXT PRIMARY KEY, reviewer TEXT, created_at TEXT, report TEXT);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY, at TEXT, reviewer TEXT, report_id TEXT,
    item_id INTEGER, decision TEXT, note TEXT, family_id TEXT);
CREATE TABLE IF NOT EXISTS reviewer_settings (reviewer TEXT PRIMARY KEY, language TEXT NOT NULL);
""")
if "family_id" not in {r[1] for r in db.execute("PRAGMA table_info(audit_log)")}:
    db.execute("ALTER TABLE audit_log ADD COLUMN family_id TEXT")   # databases made before claim decisions
    db.commit()

_DECIDE_LOCK = threading.Lock()   # one decision per report, even when two arrive at once
_ARCHIVE_LOCK = threading.Lock()  # searches run in worker threads; a confirm must not change the archive mid-search
_CLAIMS_LOCK = threading.Lock()
_claims: ClaimMatcher | None = None   # built on the first claim request (loads the model once)

_KEYS = {k: name for name, k in
         (pair.split(":", 1) for pair in os.getenv("ERI_REVIEWER_KEYS", "").split(",") if ":" in pair)
         if not guests.is_guest(name.strip())}


def guests_on() -> bool:
    """Both locks: the setting, and an archive that holds only the sample photos."""
    return guests.wanted() and archive.is_sample


def address(request: Request) -> str:
    """Only for the in-memory limits. Behind a proxy this comes from a header the sender can fake, so it slows
    people down but is never proof of who they are."""
    return request.client.host if request.client else ""


def key_owner(key: str, request: Request) -> str | None:
    """The reviewer with this key, or None. After too many wrong keys the address has to wait (429)."""
    who = address(request)
    if WRONG_KEYS.full(who):
        raise HTTPException(429, "Too many wrong keys. Wait 10 minutes.")
    if key not in _KEYS:
        WRONG_KEYS.add(who)
        return None
    return _KEYS[key]


def guest_may_check(who: str, request: Request) -> bool:
    """Count one check by a guest. Reviewers are not limited here."""
    return not guests.is_guest(who) or (GUEST_CHECKS.add(who) and GUEST_CHECKS_ADDRESS.add(address(request))
                                        and GUEST_CHECKS_ALL.add("all"))


def reviewer(request: Request, x_api_key: str | None = Header(None)) -> str:
    if not x_api_key:
        raise HTTPException(401, "Missing X-API-Key header")
    who = key_owner(x_api_key, request)
    if who is None:
        raise HTTPException(401, "Unknown API key")
    return who


@app.get("/healthz")
def health() -> dict:
    """For the host's health check: the app answers and can read its archive."""
    return {"ok": archive.updated_at() is not None}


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


def _audit(who: str, rid: str, item_id: int | None, decision: str, note: str, family_id: str | None = None) -> None:
    db.execute("INSERT INTO audit_log (at, reviewer, report_id, item_id, decision, note, family_id) "
               "VALUES (?,?,?,?,?,?,?)", (_now(), who, rid, item_id, decision, note, family_id))


@app.post("/submit")
async def submit(file: UploadFile = File(...), who: str = Depends(reviewer)):
    return await run_in_threadpool(submit_file, file.file, who)   # keeps other requests moving


def submit_file(f: BinaryIO, who: str) -> dict:
    """Check an uploaded file when its turn comes. Waiting files stay on disk, so a rush doesn't fill the memory."""
    size = f.seek(0, os.SEEK_END)
    f.seek(0)
    if size > MAX_BYTES:
        raise HTTPException(413, "File too large")
    if not _LINE.acquire(blocking=False):
        raise HTTPException(503, "Busy: too many searches are waiting. Try again shortly.", {"Retry-After": "15"})
    try:
        with _ONE_PHOTO:
            return submit_image(f.read(), who)
    finally:
        _LINE.release()


def _stored_copy(raw: bytes, img: np.ndarray, who: str) -> bytes:
    """What is kept for 24 hours. A guest's is a smaller copy without the file's hidden details (place, phone)."""
    if not guests.is_guest(who):
        return raw
    scale = min(1.0, GUEST_COPY_SIDE / max(img.shape[:2]))
    small = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else img
    return cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()


def submit_sample(path: Path, who: str) -> dict:
    """Check one of the sample's fixed photos. Its search runs once; later checks reuse that result, with the time
    that search took. People's own photos are always searched and their results are never kept for anyone else."""
    if path.name not in _SAMPLE_RESULTS:
        with path.open("rb") as f:
            report = submit_file(f, who)
        _SAMPLE_RESULTS[path.name] = json.dumps(
            {k: v for k, v in report.items() if k not in ("id", "status")})
        return report
    return submit_image(path.read_bytes(), who, json.loads(_SAMPLE_RESULTS[path.name]))


def _get_ready(stop: threading.Event) -> None:
    """In the background after the start: search the sample photos once, then load caption matching."""
    for path in sorted((Path(ARCHIVE_DIR).parent / "try").glob("*.jpg")):
        if stop.is_set():
            return
        with _ONE_PHOTO:
            if path.name not in _SAMPLE_RESULTS:
                _SAMPLE_RESULTS[path.name] = json.dumps(_search(decode_bytes(path.read_bytes())))
    if not stop.is_set():
        claims_matcher()


def _search(img: np.ndarray) -> dict:
    t = time.perf_counter()
    with _ARCHIVE_LOCK:
        report = match(archive, img)
    return {**report, "seconds": round(time.perf_counter() - t, 2)}


def submit_image(raw: bytes, who: str, found: dict | None = None) -> dict:
    """Match an uploaded image and store the report. Shared by POST /submit and the web review screen.
    `found` is an earlier result for exactly this image (submit_sample)."""
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, "File too large")
    try:
        img = decode_bytes(raw)
    except TooManyPixels as e:
        raise HTTPException(422, str(e)) from e
    except ValueError as e:
        raise HTTPException(415, str(e)) from e
    rid = uuid.uuid4().hex
    (UPLOADS / f"{rid}.bin").write_bytes(_stored_copy(raw, img, who))        # deleted after 24h by eri.retention
    report = {**(found or _search(img)), "id": rid, "status": "unconfirmed"}
    db.execute("INSERT INTO reports VALUES (?,?,?,?)", (rid, who, _now(), json.dumps(report)))
    db.commit()
    return report


@app.get("/reports/{rid}")
def get_report(rid: str, who: str = Depends(reviewer)):
    rid = _clean_id(rid)
    row = db.execute("SELECT reviewer, report FROM reports WHERE id=?", (rid,)).fetchone()
    if not row or not guests.can_see(who, row[0]):
        raise HTTPException(404, "No such report")
    return json.loads(row[1])


class Decision(BaseModel):
    item_id: int | None = None       # image reports
    family_id: str | None = None     # claim reports
    decision: Literal["confirm", "reject"]
    note: str = Field("", max_length=500)


@app.post("/reports/{rid}/decision")
def decide(rid: str, d: Decision, who: str = Depends(reviewer)):
    return record_decision(rid, d, who)


def record_decision(rid: str, d: Decision, who: str) -> dict:
    """One decision per report, even when two arrive at once. Shared by the API and the web screen."""
    with _DECIDE_LOCK:
        return _decide(_clean_id(rid), d, who)


def _decide(rid: str, d: Decision, who: str) -> dict:
    row = db.execute("SELECT reviewer, report FROM reports WHERE id=?", (rid,)).fetchone()
    if not row:
        raise HTTPException(404, "No such report")
    submitter, report = row[0], json.loads(row[1])
    if who != submitter:
        raise HTTPException(403, "Only the reviewer who submitted this report can decide on it; nothing was recorded.")
    if report.get("status", "unconfirmed") != "unconfirmed":
        raise HTTPException(409, f"Report already {report['status']} by {report.get('decided_by')}")
    if report.get("kind") == "claim":
        return _decide_claim(rid, report, d, who)
    if d.item_id is None:
        raise HTTPException(400, "item_id is required for an image report")
    cand = next((c for c in report["candidates"] if c["item_id"] == d.item_id), None)
    if cand is None:
        raise HTTPException(400, "item_id is not a candidate in this report")

    added = None
    if archive.is_sample:
        report["practice"] = True        # the sample archive never grows: an upload must not be shown to strangers
    elif d.decision == "confirm":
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
        with _ARCHIVE_LOCK:
            added = archive.add_item(img, meta, reviewer=who)

    _audit(who, rid, d.item_id, d.decision, d.note)
    if added is not None:
        _audit(who, rid, added, "archive_add",
               f"submitted image added as item {added}; confirmed as matching item {d.item_id}")
    report["status"] = "confirmed" if d.decision == "confirm" else "rejected"
    report["decided_by"] = who
    if d.decision == "confirm":
        report["confirmed_item_id"] = d.item_id
    if added is not None:
        report["added_item_id"] = added
    db.execute("UPDATE reports SET report=? WHERE id=?", (json.dumps(report), rid))
    db.commit()
    return {"ok": True, "status": report["status"], "decided_by": who, "added_item_id": added}


def _decide_claim(rid: str, report: dict, d: Decision, who: str) -> dict:
    """A claim decision is only recorded: nothing is added to the known claims."""
    if not d.family_id:
        raise HTTPException(400, "family_id is required for a claim report")
    if not any(c["family_id"] == d.family_id for c in report["candidates"]):
        raise HTTPException(400, "family_id is not a candidate in this report")
    _audit(who, rid, None, d.decision, d.note, family_id=d.family_id)
    report["status"] = "confirmed" if d.decision == "confirm" else "rejected"
    report["decided_by"] = who
    report["decided_family_id"] = d.family_id
    db.execute("UPDATE reports SET report=? WHERE id=?", (json.dumps(report), rid))
    db.commit()
    return {"ok": True, "status": report["status"], "decided_by": who, "added_item_id": None}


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
    return submit_claim(body.text, who)


def submit_claim(text: str, who: str) -> dict:
    """Match a caption or claim text and store the report. Shared by POST /claims/match and the web screen."""
    text = (text or "").strip()[:MAX_CHARS]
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


class Settings(BaseModel):
    language: Literal["en", "pcm"]


def saved_language(who: str) -> str | None:
    """The language the reviewer chose, or None when they never chose one."""
    row = db.execute("SELECT language FROM reviewer_settings WHERE reviewer=?", (who,)).fetchone()
    return row[0] if row else None


def _settings(who: str) -> dict:
    return {"reviewer": who, "language": saved_language(who) or "en"}


@app.get("/me/settings")
def get_settings(who: str = Depends(reviewer)):
    return _settings(who)


@app.put("/me/settings")
def put_settings(s: Settings, who: str = Depends(reviewer)):
    return set_language(who, s.language)


def set_language(who: str, language: str) -> dict:
    db.execute("INSERT INTO reviewer_settings (reviewer, language) VALUES (?, ?) "
               "ON CONFLICT(reviewer) DO UPDATE SET language=excluded.language", (who, language))
    db.commit()
    return _settings(who)


def _reports_for_web(who: str | None = None, batch: int = 50) -> Iterator[tuple[str, str, str, dict]]:
    """Newest reports first: (id, submitting reviewer, created_at, report); only `who`'s when given.
    Read in batches, so a page stops as soon as it has enough rows and old reports stay reachable."""
    offset = 0
    while True:
        rows = db.execute("SELECT id, reviewer, created_at, report FROM reports WHERE ?1 IS NULL OR reviewer = ?1 "
                          "ORDER BY created_at DESC, rowid DESC LIMIT ?2 OFFSET ?3", (who, batch, offset)).fetchall()
        for r in rows:
            yield r[0], r[1], r[2], json.loads(r[3])
        if len(rows) < batch:
            return
        offset += batch


def _report_row(rid: str) -> tuple[str, str, dict] | None:
    row = db.execute("SELECT reviewer, created_at, report FROM reports WHERE id=?", (_clean_id(rid),)).fetchone()
    return (row[0], row[1], json.loads(row[2])) if row else None


# The web review screen (eri/web). Imported last: it uses the functions above.
from eri.web.routes import install as _install_web  # noqa: E402

_install_web(app)
