"""Image loading, normalisation and ORB local features."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

MAX_SIDE = 800          # model card C4: longest side at most 800 px
N_FEATURES = 1000
MAX_PIXELS = 25_000_000           # uploads: PNG and WebP
MAX_PIXELS_JPEG = 64_000_000      # uploads: JPEG; phones take up to 50 megapixels and more
HALF_FROM = 16_000_000


def load_image(path: str | Path) -> np.ndarray:
    data = np.fromfile(str(path), dtype=np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"Could not read image: {path}")
    return img


class TooManyPixels(ValueError):
    """The picture would need too much memory to open."""


def image_header(raw: bytes) -> tuple[str, int, int] | None:
    """(format, width, height) of a JPEG, PNG or WebP, read from its header without opening the picture."""
    if raw[:8] == b"\x89PNG\r\n\x1a\n" and raw[12:16] == b"IHDR" and len(raw) >= 24:
        return "png", int.from_bytes(raw[16:20], "big"), int.from_bytes(raw[20:24], "big")
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP" and len(raw) >= 30:
        if raw[12:16] == b"VP8X":
            return "webp", int.from_bytes(raw[24:27], "little") + 1, int.from_bytes(raw[27:30], "little") + 1
        if raw[12:16] == b"VP8L":
            bits = int.from_bytes(raw[21:25], "little")
            return "webp", (bits & 0x3FFF) + 1, (bits >> 14 & 0x3FFF) + 1
        if raw[12:16] == b"VP8 ":
            return "webp", int.from_bytes(raw[26:28], "little") & 0x3FFF, int.from_bytes(raw[28:30], "little") & 0x3FFF
    if raw[:2] == b"\xff\xd8":
        i = 2
        while (i := raw.find(b"\xff", i)) != -1 and i + 9 <= len(raw):
            marker = raw[i + 1]
            if marker == 0xFF:
                i += 1
            elif marker in (0x00, 0x01) or 0xD0 <= marker <= 0xD8:      # no length follows
                i += 2
            elif marker in (0xD9, 0xDA):                                # picture data before any size
                return None
            elif 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                return "jpeg", int.from_bytes(raw[i + 7:i + 9], "big"), int.from_bytes(raw[i + 5:i + 7], "big")
            else:
                i += 2 + int.from_bytes(raw[i + 2:i + 4], "big")
    return None


def decode_bytes(raw: bytes) -> np.ndarray:
    """Open an uploaded JPEG, PNG or WebP. A small file can unpack into a huge picture, so its size is checked first.
    Large JPEGs are opened at half size, which needs far less memory and is still well above MAX_SIDE."""
    head = image_header(raw)
    if head is None:
        raise ValueError("Uploaded file is not a readable image")
    kind, w, h = head
    if w * h > (MAX_PIXELS_JPEG if kind == "jpeg" else MAX_PIXELS):
        raise TooManyPixels("Image has too many pixels")
    half = kind == "jpeg" and w * h > HALF_FROM and min(w, h) >= 2 * MAX_SIDE
    try:
        img = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_REDUCED_COLOR_2 if half else cv2.IMREAD_COLOR)
    except cv2.error:
        img = None
    if img is None:
        raise ValueError("Uploaded file is not a readable image")
    return img


def normalise(img: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    scale = MAX_SIDE / max(h, w)
    if scale < 1:
        img = cv2.resize(img, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)
    return img


_orb = cv2.ORB_create(nfeatures=N_FEATURES)


def orb_features(img: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return (points Nx2 float32, descriptors Nx32 uint8). Empty arrays if none."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    kps, des = _orb.detectAndCompute(gray, None)
    if des is None or not kps:
        return np.zeros((0, 2), np.float32), np.zeros((0, 32), np.uint8)
    pts = np.float32([k.pt for k in kps])
    return pts, des
