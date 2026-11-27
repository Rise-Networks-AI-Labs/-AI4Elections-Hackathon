"""Perceptual hashes (pHash, dHash) implemented with OpenCV + NumPy.

Hashes are 64-bit and stored as 16-character hex strings so they fit in SQLite
without signed-integer overflow.
"""
from __future__ import annotations

import cv2
import numpy as np


def _gray(img: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    if img.ndim == 3:
        img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return cv2.resize(img, size, interpolation=cv2.INTER_AREA)


def _pack(bits: np.ndarray) -> str:
    value = 0
    for b in bits.flatten():
        value = (value << 1) | int(b)
    return f"{value:016x}"


def phash(img: np.ndarray) -> str:
    """DCT-based perceptual hash. Robust to compression and resizing."""
    g = _gray(img, (32, 32)).astype(np.float32)
    low = cv2.dct(g)[:8, :8]
    median = np.median(low.flatten()[1:])  # skip the DC term
    return _pack(low > median)


def dhash(img: np.ndarray) -> str:
    """Difference hash: compares neighbouring pixels on a 9x8 thumbnail."""
    g = _gray(img, (9, 8)).astype(np.int16)
    return _pack(g[:, 1:] > g[:, :-1])


def hamming(a: str, b: str) -> int:
    return (int(a, 16) ^ int(b, 16)).bit_count()
