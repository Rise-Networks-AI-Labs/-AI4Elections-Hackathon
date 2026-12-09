"""YarnGPT API client: Nigerian-accented text-to-speech and speech-to-text.

Built from YarnGPT's developer docs (base https://api.yarngpt.ai, routes under
/api/v1/*, `Authorization: Bearer <key>`). Check field names against their
current docs if a call fails.

Verity uses YarnGPT only to *read out* fixed text (card answers and system
lines) and to *transcribe* questions. It never sends `target_language`: that
option machine-translates the text, which would put unreviewed wording in
front of voters.

Privacy note (from YarnGPT's docs): audio uploaded to the transcription route
is kept on YarnGPT's side for 12 months and the transcript is kept after that.
Verity itself stores neither.
"""

from __future__ import annotations

import time
import uuid

RETRY_STATUSES = {500, 502, 503, 504}


class YarnGPTError(Exception):
    """A YarnGPT call failed."""


class YarnGPTClient:
    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.yarngpt.ai",
        http=None,
        sleep=time.sleep,
        clock=time.monotonic,
        timeout: float = 20.0,
        http_timeout: float = 30.0,
    ):
        if not api_key:
            raise YarnGPTError("No YarnGPT API key configured.")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self._http = http
        self._sleep = sleep
        self._clock = clock
        self.timeout = timeout
        self.http_timeout = http_timeout

    @classmethod
    def for_stt(cls, settings, **kwargs) -> "YarnGPTClient":
        """Speech-to-text client. The whole transcription (upload, retries and
        polling) must finish within STT_TIMEOUT seconds."""
        kwargs.setdefault("timeout", float(getattr(settings, "stt_timeout", 20.0) or 20.0))
        return cls(settings.stt_api_key, settings.yarngpt_base_url, **kwargs)

    @classmethod
    def for_voice(cls, settings, **kwargs) -> "YarnGPTClient":
        return cls(settings.voice_api_key, settings.yarngpt_base_url, **kwargs)

    @property
    def http(self):
        if self._http is None:
            import httpx

            self._http = httpx.Client(timeout=self.http_timeout)
        return self._http

    # -- plumbing --------------------------------------------------------------

    def _deadline(self) -> float:
        """The time by which one whole operation (upload, retries, polling) must end."""
        return self._clock() + self.timeout

    def _remaining(self, deadline: float | None) -> float:
        if deadline is None:
            return self.http_timeout
        left = deadline - self._clock()
        if left <= 0:
            raise YarnGPTError(f"gave up after {self.timeout:.0f} s")
        return min(self.http_timeout, left)

    def _request(self, method: str, path: str, idempotency_key: str | None = None, deadline: float | None = None, **kwargs):
        headers = {"Authorization": f"Bearer {self.api_key}"}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        url = self.base_url + path
        last = ""
        # One retry on a 5xx or a network error. With an Idempotency-Key the docs
        # say the identical request is always safe to resend.
        for attempt in range(2):
            if attempt:
                if deadline is not None and self._clock() + 1 >= deadline:
                    break  # no time left for a retry
                self._sleep(1)
            try:
                resp = self.http.request(method, url, headers=headers, timeout=self._remaining(deadline), **kwargs)
            except Exception as exc:  # noqa: BLE001
                last = f"{type(exc).__name__}"
                continue
            if resp.status_code in RETRY_STATUSES:
                last = f"HTTP {resp.status_code}"
                continue
            if resp.status_code >= 400:
                raise YarnGPTError(f"{method} {path} failed: HTTP {resp.status_code} {_error_code(resp)}")
            return resp
        raise YarnGPTError(f"{method} {path} failed: {last}")

    def _poll(self, path: str, deadline: float | None = None) -> dict:
        """Poll a job every 1 s, backing off to 5 s, until it completes or fails."""
        if deadline is None:
            deadline = self._deadline()
        delay = 1.0
        while True:
            job = self._request("GET", path, deadline=deadline).json()
            status = job.get("status")
            if status in ("completed", "failed"):
                return job
            if self._clock() + delay > deadline:
                raise YarnGPTError(f"job {path} did not finish within {self.timeout:.0f} s")
            self._sleep(delay)
            delay = min(delay * 2, 5.0)

    # -- speech to text ----------------------------------------------------------

    def transcribe(self, audio: bytes, filename: str = "question.wav", mime: str = "audio/wav") -> str:
        """Upload audio, wait for the transcript and return it ("" for silence)."""
        deadline = self._deadline()
        key = uuid.uuid4().hex
        resp = self._request(
            "POST", "/api/v1/asr", idempotency_key=key, deadline=deadline, files={"file": (filename, audio, mime)}
        )
        job_id = resp.json().get("job_id")
        if not job_id:
            raise YarnGPTError("transcription upload returned no job_id")
        job = self._poll(f"/api/v1/asr/{job_id}", deadline)
        if job.get("status") != "completed":
            raise YarnGPTError(f"transcription failed: {job.get('error_code') or 'unknown'}")
        return job.get("transcript") or ""

    # -- text to speech ------------------------------------------------------------

    def voices(self) -> list:
        data = self._request("GET", "/api/v1/voices").json()
        return data.get("voices", data) if isinstance(data, dict) else data

    def synthesize(self, text: str, voice: str | None = None, output_format: str = "mp3") -> bytes:
        """Queued TTS job (for card clips): submit, poll, then download the audio."""
        body = {"text": text, "output_format": output_format}
        if voice:
            body["voice"] = voice
        resp = self._request("POST", "/api/v1/tts", idempotency_key=uuid.uuid4().hex, json=body)
        job_id = resp.json().get("job_id")
        if not job_id:
            raise YarnGPTError("TTS request returned no job_id")
        job = self._poll(f"/api/v1/status/{job_id}")
        if job.get("status") != "completed" or not job.get("audio_url"):
            raise YarnGPTError(f"TTS failed: {job.get('user_message') or 'no audio'}")
        # audio_url is a signed storage link: fetch it WITHOUT our API key.
        audio = self.http.request("GET", job["audio_url"], follow_redirects=True)
        if audio.status_code >= 400 or not audio.content:
            raise YarnGPTError(f"could not download TTS audio: HTTP {audio.status_code}")
        return audio.content

    def speak(self, text: str, voice: str | None = None, output_format: str = "mp3") -> bytes:
        """Real-time TTS: the audio comes back in the same response (for the phone line)."""
        body = {"text": text, "output_format": output_format}
        if voice:
            body["voice"] = voice
        resp = self._request(
            "POST", "/api/v1/streaming/conversation", idempotency_key=uuid.uuid4().hex, json=body
        )
        if not resp.content:
            raise YarnGPTError("real-time TTS returned no audio")
        return resp.content


def _error_code(resp) -> str:
    try:
        data = resp.json()
    except Exception:  # noqa: BLE001
        return ""
    err = data.get("error") if isinstance(data, dict) else None
    if isinstance(err, dict):
        return str(err.get("code") or "")
    return str(data.get("code") or "") if isinstance(data, dict) else ""


def yarngpt_stt(wav: bytes, settings, lang_hint: str | None):
    """Speech provider `yarngpt`. YarnGPT reports no spoken language or confidence,
    so lang and lang_confidence are None and Verity lets the matcher pick the language."""
    from engine.speech import ProviderResult

    text = YarnGPTClient.for_stt(settings).transcribe(wav)
    return ProviderResult(text=text, lang=None, lang_confidence=None)
