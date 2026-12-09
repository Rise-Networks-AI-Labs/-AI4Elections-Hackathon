"""Meta (WhatsApp Cloud API) helpers: webhook signatures and a small Graph API client.

Field names follow Meta's WhatsApp Cloud API docs
(https://developers.facebook.com/docs/whatsapp/cloud-api). If a call fails,
check them against Meta's current docs first.
"""

from __future__ import annotations

import hashlib
import hmac
import time
from pathlib import Path


class GraphError(Exception):
    """A Graph API call failed twice."""


def verify_signature(app_secret: str, body: bytes, header: str | None) -> bool:
    """Check `X-Hub-Signature-256: sha256=<hex HMAC-SHA256 of the raw body>`."""
    if not app_secret or not header:
        return False
    if not header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header[len("sha256="):].strip())


class GraphClient:
    def __init__(self, settings, sleep=time.sleep, http=None):
        self.settings = settings
        self.base = f"https://graph.facebook.com/{settings.graph_api_version}"
        self._sleep = sleep
        self._http = http

    @property
    def http(self):
        if self._http is None:
            import httpx

            self._http = httpx.Client(timeout=20)
        return self._http

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.settings.whatsapp_token}"}

    def _request(self, method: str, url: str, **kwargs):
        if not url.startswith("http"):
            url = self.base + url
        last = None
        for attempt in range(2):
            if attempt:
                self._sleep(2)
            try:
                resp = self.http.request(method, url, headers=self._headers(), **kwargs)
                if resp.status_code < 400:
                    return resp
                last = f"HTTP {resp.status_code}"
            except Exception as exc:  # noqa: BLE001 - network errors get one retry
                last = f"{type(exc).__name__}: {exc}"
        raise GraphError(f"{method} {url.split('?')[0]} failed: {last}")

    @property
    def _messages_path(self) -> str:
        return f"/{self.settings.whatsapp_phone_number_id}/messages"

    def send_text(self, to: str, body: str) -> dict:
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to,
            "type": "text",
            "text": {"preview_url": False, "body": body},
        }
        return self._request("POST", self._messages_path, json=payload).json()

    def upload_media(self, path, mime: str = "audio/ogg") -> str:
        p = Path(path)
        files = {"file": (p.name, p.read_bytes(), mime)}
        data = {"messaging_product": "whatsapp", "type": mime}
        resp = self._request("POST", f"/{self.settings.whatsapp_phone_number_id}/media", files=files, data=data)
        return resp.json()["id"]

    def send_audio(self, to: str, media_id: str) -> dict:
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to,
            "type": "audio",
            "audio": {"id": media_id},
        }
        return self._request("POST", self._messages_path, json=payload).json()

    def download_media(self, media_id: str) -> tuple[bytes, str]:
        info = self._request("GET", f"/{media_id}").json()
        url = info.get("url")
        if not url:
            raise GraphError("media has no url")
        resp = self._request("GET", url)
        return resp.content, info.get("mime_type") or resp.headers.get("content-type", "")
