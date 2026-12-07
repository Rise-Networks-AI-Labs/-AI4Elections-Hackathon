"""Routes for the landing page (/) and the web review screen (/app). Installed into the API app by eri.api.main.

Every page works without JavaScript. The API key is only typed on the sign-in page; after that a signed,
HttpOnly, SameSite=Strict cookie names the reviewer (eri.web.session). Every POST carries a CSRF token.
The pages reuse the API's own functions (submit_image, submit_claim, record_decision, set_language), so the
rules for decisions, the learn step and the audit log are exactly the API's.
"""
from __future__ import annotations

import logging
import os
import secrets
from itertools import islice
from pathlib import Path
from typing import BinaryIO
from urllib.parse import quote, urlencode

from fastapi import APIRouter, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, FileSystemLoader, select_autoescape

from eri import guests
from eri.api import main as api
from eri.demo import TRY
from eri.retention import forget_guest

from . import views
from .i18n import LANGS, demo_strings, strings, translator
from .landing import CASES, PHOTOS, demo_photos
from .session import COOKIE, MAX_AGE, Session, Signer, csrf_ok

log = logging.getLogger("eri.web")
HERE = Path(__file__).resolve().parent
STATIC = HERE / "static"
PAGE = 20
LANG_COOKIE = "eri_lang"     # "en" or "pcm", nothing else; the choice of a visitor who is not signed in
THEME_COOKIE = "eri_theme"   # "light" or "dark"
THEMES = ("light", "dark")
PREF_MAX_AGE = 365 * 24 * 3600

CSP = ("default-src 'self'; img-src 'self' data: blob:; script-src 'self'; style-src 'self'; font-src 'self'; "
       "connect-src 'self'; form-action 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'")

env = Environment(loader=FileSystemLoader(HERE / "templates"), autoescape=select_autoescape(["html"]),
                  trim_blocks=True, lstrip_blocks=True)
router = APIRouter(prefix="/app", include_in_schema=False)
landing_router = APIRouter(include_in_schema=False)


# ---------- setup ----------

def install(app: FastAPI) -> None:
    secret = os.getenv("ERI_SESSION_SECRET", "").strip()
    if not secret:
        secret = secrets.token_urlsafe(32)
        log.warning("ERI_SESSION_SECRET is not set: using a random secret, so sign-ins end when the server restarts")
    app.state.web_signer = Signer(secret)
    app.state.web_fonts = any((STATIC / "fonts").glob("*.woff2"))
    app.mount("/app/static", StaticFiles(directory=STATIC), name="app-static")
    app.include_router(router)
    app.include_router(landing_router)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        if request.url.path == "/" or request.url.path.startswith("/app"):
            response.headers["Content-Security-Policy"] = CSP
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            if request.url.scheme == "https":
                response.headers["Strict-Transport-Security"] = "max-age=31536000"
            response.headers["Permissions-Policy"] = "camera=(self), microphone=(), geolocation=()"
            if not request.url.path.startswith("/app/static"):
                response.headers.setdefault("Cache-Control", "no-store")   # images set their own private caching
        return response


# ---------- helpers ----------

def _session(request: Request) -> Session | None:
    s = request.app.state.web_signer.read(request.cookies.get(COOKIE))
    if s is None:
        return None
    if guests.is_guest(s.reviewer):
        return s if api.guests_on() else None
    return s if s.reviewer in set(api._KEYS.values()) else None      # a removed key ends the session


def _lang(who: str) -> str:
    lang = api._settings(who)["language"]
    return lang if lang in LANGS else "en"


def _page_lang(request: Request, session: Session | None) -> str:
    """The reviewer's saved language; for a visitor or guest, the one chosen in this browser; else English."""
    saved = session and not guests.is_guest(session.reviewer)
    lang = _lang(session.reviewer) if saved else request.cookies.get(LANG_COOKIE)
    return lang if lang in LANGS else "en"


def _remember_lang(request: Request, response: Response, lang: str) -> None:
    response.set_cookie(LANG_COOKIE, lang, max_age=PREF_MAX_AGE, httponly=True, samesite="lax",
                        secure=request.url.scheme == "https", path="/")


def _here(request: Request) -> str:
    """This page's address without one-time messages, so a language change comes back to it."""
    q = urlencode([(k, v) for k, v in request.query_params.multi_items() if k not in ("e", "m")])
    return request.url.path + (f"?{q}" if q else "")


def _page(request: Request, name: str, session: Session | None, status: int = 200, **ctx) -> HTMLResponse:
    lang = _page_lang(request, session)
    theme = request.cookies.get(THEME_COOKIE)
    for k in ("error", "message"):               # only known message keys from the address bar
        if ctx.get(k) and ctx[k] not in strings(lang):
            ctx[k] = ""
    html = env.get_template(name).render(
        t=translator(lang), lang=lang, me=session.reviewer if session else None,
        csrf=session.csrf if session else "", fonts=request.app.state.web_fonts,
        path=request.url.path, here=_here(request), is_guest=guests.is_guest(session.reviewer if session else None),
        guests_on=api.guests_on(), practice=api.archive.is_sample,
        theme=theme if theme in THEMES else "", **ctx)
    return HTMLResponse(html, status_code=status)


def _to_login(request: Request) -> RedirectResponse:
    nxt = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    return RedirectResponse(f"/app/login?next={quote(nxt)}", status_code=303)


def _safe_next(nxt: str | None) -> str:
    return nxt if nxt and nxt.startswith("/app") and not nxt.startswith("//") and "\\" not in nxt else "/app/check"


def _redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)


def _own_recent(who: str, t, n: int = 3) -> list[dict]:
    return [views.list_row(rid, sub, at, rep, t) for rid, sub, at, rep in islice(api._reports_for_web(who), n)]


# ---------- landing page ----------

@landing_router.get("/", response_class=HTMLResponse)
def landing(request: Request):
    """The public page. It reads nothing from the archive and takes no uploads: its demo runs in the browser."""
    s = _session(request)
    lang = _page_lang(request, s)
    return HTMLResponse(env.get_template("landing.html").render(
        t=translator(lang, landing=True), lang=lang, js=demo_strings(lang), csrf=s.csrf if s else "", here="/",
        guests_on=api.guests_on(),
        fonts=request.app.state.web_fonts, cases=CASES, note=views.NOTE,
        photos=demo_photos(), credits=[p for p in PHOTOS.values() if p["src"] and p["credit"]]))


@landing_router.post("/language")
def choose_language(request: Request, language: str = Form(""), next: str = Form(""), csrf: str = Form("")):
    """The language menu on every page. Signed in: saved to the account (CSRF-checked). Always: the cookie."""
    resp = _redirect("/" if next == "/" else _safe_next(next))
    s = _session(request)
    if language not in LANGS or (s and not csrf_ok(s, csrf)):
        return resp
    if s and not guests.is_guest(s.reviewer):      # a guest's choice stays in the cookie
        api.set_language(s.reviewer, language)
    _remember_lang(request, resp, language)
    return resp


# ---------- sign in ----------

@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
def home(request: Request):
    return _redirect("/app/check" if _session(request) else "/app/login")


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, next: str = "", e: str = "", tab: str = ""):
    if _session(request):
        return _redirect(_safe_next(next))
    as_guest = api.guests_on() and (tab != "reviewer" or not api._KEYS)
    return _login_page(request, next, "guest" if as_guest else "reviewer", e)


def _login_page(request: Request, nxt: str, tab: str, error: str = "", status: int = 200) -> HTMLResponse:
    return _page(request, "login.html", None, status=status, next=_safe_next(nxt), tab=tab, error=error,
                 photo=PHOTOS["S-01"], has_reviewers=bool(api._KEYS))


@router.post("/guest")
def continue_as_guest(request: Request, next: str = Form("")):
    """Start a guest session: a random name in the signed cookie, nothing stored."""
    if not api.guests_on():
        return _redirect("/app/login")
    resp = _redirect(_safe_next(next))
    if not _session(request):
        if not api.GUEST_STARTS.add(api.address(request)):
            return _login_page(request, next, "guest", "err_wait", 429)
        _sign_in(request, resp, guests.new_name())
    return resp


def _sign_in(request: Request, resp: Response, who: str) -> None:
    cookie, _ = request.app.state.web_signer.issue(who)
    resp.set_cookie(COOKIE, cookie, max_age=MAX_AGE, httponly=True, samesite="strict",
                    secure=request.url.scheme == "https", path="/")      # "/" so the landing page knows the language


@router.post("/login")
def login(request: Request, key: str = Form(""), next: str = Form("")):
    try:
        who = api.key_owner(key.strip(), request)
    except HTTPException:
        return _login_page(request, next, "reviewer", "login_wait", 429)
    if not who:
        return _login_page(request, next, "reviewer", "login_error", 401)
    resp = _redirect(_safe_next(next))
    _sign_in(request, resp, who)
    chosen, saved = request.cookies.get(LANG_COOKIE), api.saved_language(who)
    if saved is None and chosen in LANGS:
        api.set_language(who, chosen)      # first choice, made before signing in
    elif saved is not None:
        _remember_lang(request, resp, saved)
    return resp


@router.post("/logout")
def logout(request: Request, csrf: str = Form("")):
    s = _session(request)
    if s and not csrf_ok(s, csrf):
        raise HTTPException(403, "Bad CSRF token")
    if s and guests.is_guest(s.reviewer):
        forget_guest(s.reviewer, Path(api.ARCHIVE_DIR) / "archive.db", api.UPLOADS)
    resp = _redirect("/app/login")
    resp.delete_cookie(COOKIE, path="/")
    return resp


# ---------- check ----------

@router.get("/check", response_class=HTMLResponse)
def check_page(request: Request, mode: str = "photo", e: str = ""):
    s = _session(request)
    if not s:
        return _to_login(request)
    return _page(request, "check.html", s, mode="text" if mode == "text" else "photo", error=e,
                 recent=_own_recent(s.reviewer, translator(_page_lang(request, s))),
                 samples=list(TRY) if api.archive.is_sample else [])


@router.post("/check/photo")
async def check_photo(request: Request, file: UploadFile | None = File(None), csrf: str = Form("")):
    s = _session(request)
    if not s:
        return _to_login(request)
    if not csrf_ok(s, csrf):
        return _redirect("/app/check?e=err_csrf")
    if file is None or not file.size:
        return _redirect("/app/check?e=err_no_file")
    return await _check_image(request, file.file, s)


@router.post("/check/sample")
async def check_sample(request: Request, sample: str = Form(""), csrf: str = Form("")):
    """Check one of the sample's ready-made photos, exactly as if it had been uploaded."""
    s = _session(request)
    if not s:
        return _to_login(request)
    if not csrf_ok(s, csrf):
        return _redirect("/app/check?e=err_csrf")
    path = _sample_photo(sample)
    if path is None:
        return _redirect("/app/check?e=err_no_file")
    return await _check_image(request, path, s)


def _sample_photo(name: str) -> Path | None:
    """A photo made by eri.demo, by its known name only, and only beside a sample archive."""
    if name not in TRY or not api.archive.is_sample:
        return None
    path = Path(api.ARCHIVE_DIR).parent / "try" / f"{name}.jpg"
    return path if path.is_file() else None


async def _check_image(request: Request, f: BinaryIO | Path, s: Session) -> RedirectResponse:
    if not api.guest_may_check(s.reviewer, request):
        return _redirect("/app/check?e=err_wait")
    try:
        report = await run_in_threadpool(api.submit_sample if isinstance(f, Path) else api.submit_file, f, s.reviewer)
    except HTTPException as ex:
        codes = {413: "err_too_big", 415: "err_not_image", 422: "err_pixels", 503: "err_busy"}
        code = codes.get(ex.status_code, "err_failed")
        return _redirect(f"/app/check?e={code}")
    except Exception:
        log.exception("image check failed")
        return _redirect("/app/check?e=err_failed")
    return _redirect(f"/app/reports/{report['id']}")


@router.post("/check/text")
def check_text(request: Request, text: str = Form(""), csrf: str = Form("")):
    s = _session(request)
    if not s:
        return _to_login(request)
    if not csrf_ok(s, csrf):
        return _redirect("/app/check?mode=text&e=err_csrf")
    if not text.strip():
        return _redirect("/app/check?mode=text&e=err_no_text")
    if not api.guest_may_check(s.reviewer, request):
        return _redirect("/app/check?mode=text&e=err_wait")
    try:
        report = api.submit_claim(text, s.reviewer)
    except Exception:
        log.exception("claim check failed")
        return _redirect("/app/check?mode=text&e=err_failed")
    return _redirect(f"/app/reports/{report['id']}")


# ---------- reports ----------

@router.get("/reports", response_class=HTMLResponse)
def reports_page(request: Request, filter: str = "all", page: int = 1):
    s = _session(request)
    if not s:
        return _to_login(request)
    flt = filter if filter in views.FILTERS else "all"
    page = max(1, page)
    t = translator(_page_lang(request, s))
    mine_only = s.reviewer if guests.is_guest(s.reviewer) else None
    rows = (views.list_row(rid, sub, at, rep, t) for rid, sub, at, rep in api._reports_for_web(mine_only)
            if guests.can_see(s.reviewer, sub))
    rows = list(islice((r for r in rows if views.keep(r, flt)), page * PAGE + 1))   # one extra: is there more?
    shown = rows[: page * PAGE]
    return _page(request, "reports.html", s, rows=shown, filter=flt, filters=list(views.FILTERS),
                 more=len(rows) > len(shown), next_page=page + 1)


@router.get("/reports/{rid}", response_class=HTMLResponse)
def report_page(request: Request, rid: str, c: str = "", e: str = "", m: str = ""):
    s = _session(request)
    if not s:
        return _to_login(request)
    row = api._report_row(rid)
    if row is None or not guests.can_see(s.reviewer, row[0]):
        return _page(request, "missing.html", s, status=404)
    submitter, created_at, report = row
    open_n = int(c) if c.isascii() and c.isdigit() and len(c) < 3 else None
    view = views.report_view(rid.strip(), report, submitter, s.reviewer, translator(_page_lang(request, s)), open_n)
    upload_ok = view["kind"] == "image" and view["is_owner"] and api._upload_path(rid.strip()) is not None
    return _page(request, "report.html", s, r=view, created=views.nice_time(created_at),
                 upload_ok=upload_ok, error=e, message=m)


@router.post("/reports/{rid}/decide")
def decide(request: Request, rid: str, decision: str = Form(...), item_id: str = Form(""),
           family_id: str = Form(""), csrf: str = Form("")):
    s = _session(request)
    if not s:
        return _to_login(request)
    back = f"/app/reports/{quote(rid.strip())}"
    if not csrf_ok(s, csrf):
        return _redirect(f"{back}?e=err_csrf")
    if decision not in ("confirm", "reject"):
        return _redirect(f"{back}?e=err_failed")
    try:
        d = api.Decision(decision=decision, item_id=int(item_id) if item_id.strip() else None,
                         family_id=family_id.strip() or None)
        api.record_decision(rid, d, s.reviewer)
    except HTTPException as ex:
        codes = {403: "alert_not_yours", 409: "alert_already", 410: "alert_upload_gone"}
        code = codes.get(ex.status_code, "err_failed")
        return _redirect(f"{back}?e={code}")
    except ValueError:
        return _redirect(f"{back}?e=err_failed")
    return _redirect(f"{back}?m=msg_recorded")


# ---------- media ----------

def _image_type(head: bytes) -> str | None:
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return None


@router.get("/media/upload/{rid}")
def media_upload(request: Request, rid: str):
    """The submitted image, only for the reviewer who sent it, only until the 24-hour deletion."""
    s = _session(request)
    if not s:
        return Response(status_code=401)
    row = api._report_row(rid)
    if row is None:
        return Response(status_code=404)
    if row[0] != s.reviewer:
        return Response(status_code=403)
    path = api._upload_path(rid.strip())
    if path is None:
        return Response(status_code=410)
    with path.open("rb") as f:
        kind = _image_type(f.read(16))
    if kind is None:
        return Response(status_code=415)
    return FileResponse(path, media_type=kind, headers={"Cache-Control": "private, max-age=300"})


@router.get("/media/try/{name}")
def media_try(request: Request, name: str):
    path = _sample_photo(name) if _session(request) else None
    if path is None:
        return Response(status_code=404)
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


@router.get("/media/thumb/{item_id}")
def media_thumb(request: Request, item_id: int):
    if not _session(request):
        return Response(status_code=401)
    p = api.archive.thumbnail_path(item_id)
    if not p.is_file():
        return Response(status_code=404)
    return FileResponse(p, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


# ---------- account ----------

@router.get("/account", response_class=HTMLResponse)
def account_page(request: Request):
    s = _session(request)
    if not s:
        return _to_login(request)
    return _page(request, "account.html", s)


@router.post("/theme")
def choose_theme(request: Request, theme: str = Form(""), next: str = Form(""), csrf: str = Form("")):
    """Light or dark for every /app page, kept in this browser. Until chosen, pages follow the device's setting."""
    resp = _redirect(_safe_next(next))
    if theme in THEMES and csrf_ok(_session(request), csrf):
        resp.set_cookie(THEME_COOKIE, theme, max_age=PREF_MAX_AGE, httponly=True, samesite="lax",
                        secure=request.url.scheme == "https", path="/app")
    return resp
