"""A small sample archive, so anyone can try Ẹ̀rí without the team's fact-check archive (which stays private).

    python -m eri.demo           build it in data/demo
    python -m eri.demo serve     build it if needed, then start the app on it with guest access and a one-time key

The archive is 24 openly licensed photos of Nigeria from Wikimedia Commons (photos/, archive.csv), each with its
real photographer, upload date and page. `published` is the day the photo was uploaded to Commons, not the day
it was taken. try/ gets four photos to check, stamped TEST SAMPLE and without any made-up caption (AGENTS.md
rule 10). None of this is the archive the results in docs/EVALUATION_REPORT.md were measured on.
"""
from __future__ import annotations

import csv
import shutil
from pathlib import Path

import cv2
import numpy as np

from eri.matcher.archive import Archive
from eri.matcher.features import load_image
from eval.degrade import DEGRADATIONS

HERE = Path(__file__).resolve().parent
PHOTOS = HERE / "photos"
IN_ARCHIVE = HERE / "archive.csv"
NOT_IN_ARCHIVE = HERE / "not_in_archive.csv"
DEFAULT_OUT = Path("data/demo")
MARKER = "SAMPLE_ARCHIVE"        # only a folder with this file in it is ever replaced

# try/<name>.jpg: (photo, what is done to it)
TRY = {
    "cropped": ("voters-queue.jpg", "crop70"),
    "flipped": ("crowd-flags.jpg", "mirror"),
    "screenshot": ("ballot-boxes-table.jpg", "screenshot"),
    "not-in-archive": ("lagos-street.jpg", "jpeg35"),
}


def credits() -> list[dict[str, str]]:
    """Every photo in this folder with its author, licence and page."""
    out = []
    for path in (IN_ARCHIVE, NOT_IN_ARCHIVE):
        with path.open(newline="", encoding="utf-8") as fh:
            out += csv.DictReader(fh)
    return out


def _stamp(img: np.ndarray) -> np.ndarray:
    """TEST SAMPLE on a solid strip, readable at phone size."""
    h, w = img.shape[:2]
    scale = w / 700
    (tw, th), _ = cv2.getTextSize("TEST SAMPLE", cv2.FONT_HERSHEY_SIMPLEX, scale, 2)
    pad = round(th * 0.6)
    out = img.copy()
    cv2.rectangle(out, (0, h - th - 2 * pad), (tw + 2 * pad, h), (255, 255, 255), -1)
    cv2.putText(out, "TEST SAMPLE", (pad, h - pad), cv2.FONT_HERSHEY_SIMPLEX, scale, (30, 30, 30), 2, cv2.LINE_AA)
    return out


def build(out: Path = DEFAULT_OUT) -> Archive:
    """(Re)build the sample in `out`. Refuses a folder that holds anything this function didn't make."""
    out = Path(out)
    if out.exists() and any(out.iterdir()):
        if not (out / MARKER).is_file():
            raise SystemExit(f"{out} already has other files in it, so nothing was changed. "
                             "Choose another --out folder.")
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / MARKER).write_text("Made by python -m eri.demo, which deletes and rebuilds this folder.\n", encoding="utf-8")
    archive = Archive(out / "archive")
    archive.build_from_manifest(IN_ARCHIVE, PHOTOS, verbose=False)
    archive.mark_sample()
    (out / "try").mkdir()
    for name, (photo, how) in TRY.items():
        img = load_image(PHOTOS / photo)
        if how == "screenshot":
            img = _stamp(img)            # on the photo too, not only on the phone's border
        cv2.imwrite(str(out / "try" / f"{name}.jpg"), _stamp(DEGRADATIONS[how](img)))
    return archive


def is_built(out: Path = DEFAULT_OUT) -> bool:
    """Complete, not just started: the try photos are written last."""
    return (Path(out) / MARKER).is_file() and all((Path(out) / "try" / f"{n}.jpg").is_file() for n in TRY)
