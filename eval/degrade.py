"""The eight synthetic degradations from model card A5.

Every output is stamped TEST SAMPLE and must never be shared or published.
"""
from __future__ import annotations

import cv2
import numpy as np


def _jpeg(img, q):
    _, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, q])
    return cv2.imdecode(buf, cv2.IMREAD_COLOR)


def _scale(img, f):
    h, w = img.shape[:2]
    return cv2.resize(img, (max(1, int(w * f)), max(1, int(h * f))), interpolation=cv2.INTER_AREA)


def _crop(img, frac):
    h, w = img.shape[:2]
    ch, cw = int(h * frac), int(w * frac)
    y, x = (h - ch) // 2, (w - cw) // 2
    return img[y:y + ch, x:x + cw].copy()


def _caption(img, text="BREAKING: happening now"):
    h, w = img.shape[:2]
    bar = max(30, h // 8)
    out = np.vstack([np.zeros((bar, w, 3), np.uint8), img])
    cv2.putText(out, text, (10, int(bar * 0.7)), cv2.FONT_HERSHEY_SIMPLEX,
                bar / 50, (255, 255, 255), 2, cv2.LINE_AA)
    return out


def _screenshot(img):
    h, w = img.shape[:2]
    W = int(w * 1.1)
    H = int(W * 2.1)
    canvas = np.full((H, W, 3), 245, np.uint8)
    cv2.rectangle(canvas, (0, 0), (W, H // 18), (30, 30, 30), -1)          # status bar
    cv2.rectangle(canvas, (0, H - H // 10), (W, H), (230, 230, 230), -1)   # bottom UI
    y, x = (H - h) // 2, (W - w) // 2
    canvas[y:y + h, x:x + w] = img
    return canvas


def _rotate(img, deg):
    h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), deg, 1.0)
    return cv2.warpAffine(img, M, (w, h), borderMode=cv2.BORDER_CONSTANT)


def stamp(img):
    out = img.copy()
    cv2.putText(out, "TEST SAMPLE", (8, out.shape[0] - 8), cv2.FONT_HERSHEY_SIMPLEX,
                0.5, (0, 0, 255), 1, cv2.LINE_AA)
    return out


DEGRADATIONS = {
    "jpeg35": lambda im: _jpeg(im, 35),
    "half": lambda im: _scale(im, 0.5),
    "crop70": lambda im: _crop(im, 0.7),
    "caption": _caption,
    "screenshot": _screenshot,
    "rotate5": lambda im: _rotate(im, 5),
    "mirror": lambda im: cv2.flip(im, 1),
    "whatsapp": lambda im: _jpeg(_scale(_caption(_crop(im, 0.8)), 0.6), 25),
}


def degrade(img, name):
    return stamp(DEGRADATIONS[name](img))
