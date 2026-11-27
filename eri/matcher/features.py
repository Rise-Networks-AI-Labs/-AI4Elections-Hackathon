"""Image loading, normalisation and ORB local features."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

MAX_SIDE = 800          # model card C4: longest side at most 800 px
N_FEATURES = 1000


def load_image(path: str | Path) -> np.ndarray:
    data = np.fromfile(str(path), dtype=np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"Could not read image: {path}")
    return img


def decode_bytes(raw: bytes) -> np.ndarray:
    img = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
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
