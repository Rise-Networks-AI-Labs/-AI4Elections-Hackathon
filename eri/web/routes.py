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
from urllib.parse import quote

from fastapi import APIRouter, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, FileSystemLoader, select_autoescape

from eri.api import main as api

from . import views
from .i18n import LANGS, strings, translator
from .landing import CASES
from .session import COOKIE, MAX_AGE, Session, Signer, csrf_ok

log = logging.getLogger("eri.web")
HERE = Path(__file__).resolve().parent
STATIC = HERE / "static"
PAGE = 20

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
            if not request.url.path.startswith("/app/static"):
                response.headers.setdefault("Cache-Control", "no-store")   # images set their own private caching
        return response


# ---------- helpers ----------

def _session(request: Request) -> Session | None:
    s = request.app.state.web_signer.read(request.cookies.get(COOKIE))
    if s is None or s.reviewer not in set(api._KEYS.values()):   # a removed key ends the session
        return None
    return s


def _lang(who: str) -> str:
    lang = api._settings(who)["language"]
    return lang if lang in LANGS else "en"


def _page(request: Request, name: str, session: Session | None, status: int = 200, **ctx) -> HTMLResponse:
    lang = _lang(session.reviewer) if session else request.query_params.get("lang", "en")
    lang = lang if lang in LANGS else "en"
    for k in ("error", "message"):               # only known message keys from the address bar
        if ctx.get(k) and ctx[k] not in strings(lang):
            ctx[k] = ""
    html = env.get_template(name).render(
        t=translator(lang), lang=lang, me=session.reviewer if session else None,
        csrf=session.csrf if session else "", fonts=request.app.state.web_fonts,
        path=request.url.path, **ctx)
    return HTMLResponse(html, status_code=status)


def _to_login(request: Request) -> RedirectResponse:
    nxt = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    return RedirectResponse(f"/app/login?next={quote(nxt)}", status_code=303)


def _safe_next(nxt: str | None) -> str:
    return nxt if nxt and nxt.startswith("/app") and not nxt.startswith("//") and "\\" not in nxt else "/app/check"


def _redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)


def _own_recent(who: str, n: int = 3) -> list[dict]:
    t = translator(_lang(who))
    return [views.list_row(rid, sub, at, rep, t) for rid, sub, at, rep in islice(api._reports_for_web(who), n)]


# ---------- landing page ----------

@landing_router.get("/", response_class=HTMLResponse)
def landing(request: Request):
    """The public page. It reads nothing from the archive and takes no uploads: its demo runs in the browser."""
    return HTMLResponse(env.get_template("landing.html").render(
        t=translator("en"), fonts=request.app.state.web_fonts, cases=CASES, note=views.NOTE))


# ---------- sign in ----------

@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
def home(request: Request):
    return _redirect("/app/check" if _session(request) else "/app/login")


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, next: str = "", e: str = ""):
    if _session(request):
        return _redirect(_safe_next(next))
    return _page(request, "login.html", None, next=_safe_next(next), error=e)


@router.post("/login")
def login(request: Request, key: str = Form(""), next: str = Form("")):
    who = api._KEYS.get(key.strip())
    if not who:
        return _page(request, "login.html", None, status=401, next=_safe_next(next), error="login_error")
    cookie, _ = request.app.state.web_signer.issue(who)
    resp = _redirect(_safe_next(next))
    resp.set_cookie(COOKIE, cookie, max_age=MAX_AGE, httponly=True, samesite="strict",
                    secure=request.url.scheme == "https", path="/app")
    return resp


@router.post("/logout")
def logout(request: Request, csrf: str = Form("")):
    s = _session(request)
    if s and not csrf_ok(s, csrf):
        raise HTTPException(403, "Bad CSRF token")
    resp = _redirect("/app/login")
    resp.delete_cookie(COOKIE, path="/app")
    return resp


# ---------- check ----------

@router.get("/check", response_class=HTMLResponse)
def check_page(request: Request, mode: str = "photo", e: str = ""):
    s = _session(request)
    if not s:
        return _to_login(request)
    return _page(request, "check.html", s, mode="text" if mode == "text" else "photo", error=e,
                 recent=_own_recent(s.reviewer))


@router.post("/check/photo")
async def check_photo(request: Request, file: UploadFile | None = File(None), csrf: str = Form("")):
    s = _session(request)
    if not s:
        return _to_login(request)
    if not csrf_ok(s, csrf):
        return _redirect("/app/check?e=err_csrf")
    raw = await file.read() if file is not None else b""
    if not raw:
        return _redirect("/app/check?e=err_no_file")
    try:
        report = await run_in_threadpool(api.submit_image, raw, s.reviewer)
    except HTTPException as ex:
        code = {413: "err_too_big", 415: "err_not_image"}.get(ex.status_code, "err_failed")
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
    t = translator(_lang(s.reviewer))
    rows = (views.list_row(rid, sub, at, rep, t) for rid, sub, at, rep in api._reports_for_web())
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
    if row is None:
        return _page(request, "missing.html", s, status=404)
    submitter, created_at, report = row
    open_n = int(c) if c.isascii() and c.isdigit() and len(c) < 3 else None
    view = views.report_view(rid.strip(), report, submitter, s.reviewer, translator(_lang(s.reviewer)), open_n)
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
def account_page(request: Request, m: str = ""):
    s = _session(request)
    if not s:
        return _to_login(request)
    return _page(request, "account.html", s, message=m)


@router.post("/account/language")
def account_language(request: Request, language: str = Form("en"), csrf: str = Form("")):
    s = _session(request)
    if not s:
        return _to_login(request)
    if not csrf_ok(s, csrf) or language not in LANGS:
        return _redirect("/app/account?m=err_csrf")
    api.set_language(s.reviewer, language)
    return _redirect("/app/account?m=language_saved")
