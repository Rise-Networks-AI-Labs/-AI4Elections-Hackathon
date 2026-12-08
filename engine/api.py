"""HTTP API. Start with:  uvicorn engine.api:create_app --factory --reload   (docs at /docs)"""

from __future__ import annotations

import hmac
import sys
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, File, Form, Header, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from engine import __version__
from engine.cards import CardError
from engine.config import Settings
from engine.service import InputError, Verity
from engine.speech import MAX_BYTES, SpeechError
from engine.system_lines import line

Lang = Literal["en", "pcm", "yo", "ha", "ig"]
Channel = Literal["whatsapp", "phone", "instagram", "web", "eval"]

STATUS = {
    "invalid_input": 400,
    "invalid_cards": 400,
    "unauthorized": 401,
    "not_found": 404,
    "audio_too_long": 413,
    "unsupported_audio": 415,
    "rate_limited": 429,
    "internal": 500,
    "speech_failed": 502,
}


class AskRequest(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    lang: Optional[Lang] = None
    channel: Channel = "web"
    forwarded: bool = False


def error_response(code: str, message: str | None = None) -> JSONResponse:
    if message is None:
        message = line(code) if code in _LINE_CODES else code.replace("_", " ")
    return JSONResponse(status_code=STATUS.get(code, 500), content={"error": {"code": code, "message": message}})


_LINE_CODES = {"invalid_input", "audio_too_long", "unsupported_audio", "speech_failed", "rate_limited", "internal"}


def create_app(settings: Settings | None = None, verity: Verity | None = None, graph=None) -> FastAPI:
    settings = settings or (verity.settings if verity else Settings.from_env())
    verity = verity or Verity(settings)
    app = FastAPI(
        title="Verity",
        version=__version__,
        description="Answers voters' questions with pre-written, human-checked INEC answer cards. No generated answers.",
    )
    app.state.verity = verity
    app.state.settings = settings

    @app.exception_handler(InputError)
    async def _input_error(request: Request, exc: InputError):
        return error_response(exc.code if exc.code in STATUS else "invalid_input")

    @app.exception_handler(SpeechError)
    async def _speech_error(request: Request, exc: SpeechError):
        return error_response(exc.code)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError):
        return error_response("invalid_input")

    @app.exception_handler(Exception)
    async def _internal(request: Request, exc: Exception):
        print(f"error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return error_response("internal")

    @app.post("/v1/ask")
    def ask(body: AskRequest):
        reply = verity.ask(body.text, lang=body.lang, channel=body.channel, forwarded=body.forwarded)
        return reply.public()

    @app.post("/v1/ask/audio")
    async def ask_audio(
        file: UploadFile = File(...),
        channel: Channel = Form("web"),
        lang: Optional[Lang] = Form(None),
        forwarded: bool = Form(False),
    ):
        data = await file.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            return error_response("audio_too_long")
        reply, transcript = await run_in_threadpool(
            verity.ask_audio, data, file.content_type, channel, lang, forwarded
        )
        del data
        return {**reply.public(), "transcript": transcript}

    @app.get("/v1/audio/{card_id}/{lang}")
    def audio(card_id: str, lang: str):
        path = verity.audio_file(card_id, lang)
        if path is None:
            return error_response("not_found", "No audio for that card and language.")
        return FileResponse(path, media_type="audio/ogg")

    @app.post("/v1/reload")
    def reload(x_reload_token: Optional[str] = Header(None)):
        expected = settings.reload_token
        if not expected or not x_reload_token or not hmac.compare_digest(
            x_reload_token.encode(), expected.encode()
        ):
            return error_response("unauthorized", "Missing or wrong X-Reload-Token.")
        try:
            count = verity.reload()
        except CardError as exc:
            return error_response("invalid_cards", str(exc))
        return {"cards_live": count}

    @app.get("/v1/health")
    def health():
        return verity.health()

    if settings.whatsapp_enabled:
        from channels.meta import GraphClient
        from channels.whatsapp import WhatsAppHandler, build_router

        handler = WhatsAppHandler(verity, graph or GraphClient(settings), settings)
        app.state.whatsapp = handler
        app.include_router(build_router(handler))

    if settings.phone_enabled:
        from channels.phone import PhoneHandler
        from channels.phone import build_router as build_phone_router

        phone = PhoneHandler(verity, settings)
        app.state.phone = phone
        app.include_router(build_phone_router(phone))

    web_dir = Path(settings.web_dir) if settings.web_dir else None
    if web_dir and web_dir.is_dir():
        app.mount("/web", StaticFiles(directory=str(web_dir), html=True), name="web")

    return app
