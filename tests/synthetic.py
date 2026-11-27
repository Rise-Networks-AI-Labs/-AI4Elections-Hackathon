"""Synthetic scenes for tests. Every image carries the same fake 'outlet logo'
so boilerplate suppression is exercised: without it, every negative would match."""
from __future__ import annotations

import csv
from pathlib import Path

import cv2
import numpy as np


def logo(img):
    cv2.rectangle(img, (10, 10), (130, 50), (0, 90, 200), -1)
    cv2.putText(img, "NEWS9", (18, 42), cv2.FONT_HERSHEY_DUPLEX, 1.0, (255, 255, 255), 2)
    for i in range(5):
        cv2.circle(img, (140 + i * 12, 30), 4, (255, 255, 255), -1)
    return img


def scene(seed: int, w=640, h=480):
    rng = np.random.default_rng(seed)
    img = (rng.integers(0, 60, (h, w, 3))).astype(np.uint8)
    img = cv2.GaussianBlur(img, (0, 0), 3)
    for _ in range(40):
        color = tuple(int(c) for c in rng.integers(0, 255, 3))
        kind = rng.integers(0, 3)
        x, y = int(rng.integers(0, w)), int(rng.integers(0, h))
        if kind == 0:
            cv2.rectangle(img, (x, y), (x + int(rng.integers(10, 120)), y + int(rng.integers(10, 120))), color, -1)
        elif kind == 1:
            cv2.circle(img, (x, y), int(rng.integers(5, 60)), color, -1)
        else:
            cv2.line(img, (x, y), (int(rng.integers(0, w)), int(rng.integers(0, h))), color, int(rng.integers(1, 6)))
    for _ in range(6):
        cv2.putText(img, str(rng.integers(1000, 99999)), (int(rng.integers(0, w - 100)), int(rng.integers(20, h))),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
    return logo(img)


def make_dataset(root: Path, n_archive=12, n_neg=6):
    images, negs = root / "images", root / "negatives"
    images.mkdir(parents=True, exist_ok=True)
    negs.mkdir(parents=True, exist_ok=True)
    with open(root / "manifest.csv", "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["file", "source_url", "outlet", "published", "title", "description"])
        for i in range(n_archive):
            name = f"a{i:03}.png"
            cv2.imwrite(str(images / name), scene(i))
            wr.writerow([name, f"https://example.org/fc/{i}", "Synthetic Outlet", f"2022-07-{i + 1:02}",
                         f"Synthetic fact-check {i}", "test"])
    for j in range(n_neg):
        cv2.imwrite(str(negs / f"n{j:03}.png"), scene(1000 + j))
    return root / "manifest.csv", images, negs
