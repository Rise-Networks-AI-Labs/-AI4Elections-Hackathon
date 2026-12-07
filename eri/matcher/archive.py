"""The archive: metadata in SQLite, fingerprints and features on disk.

Layout of an archive directory (gitignored, lives under data/):
    archive.db            item metadata, hashes, reviewer decisions
    features/<id>.npz     ORB points + descriptors after boilerplate suppression
    thumbs/<id>.jpg       small preview for the side-by-side view (longest side <= THUMB_SIDE px)
    boilerplate.npz       descriptors that recur across many images (logos, banners)

Original images are NOT copied in. The archive keeps fingerprints, small thumbnails, links and
metadata only (AGENTS.md rule 8). Archives built before thumbnails existed are filled in with
`python -m eri.cli thumbs`.
"""
from __future__ import annotations

import csv
import math
import random
import sqlite3
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import cv2
import numpy as np

from eri.db import ThreadDB

from .features import load_image, normalise, orb_features
from .hashing import dhash, phash

BOILERPLATE_SAMPLE = 150      # images sampled to discover boilerplate
BOILERPLATE_DIST = 40         # Hamming distance counted as "the same feature"
BOILERPLATE_MIN_FRAC = 0.05   # feature seen in >=5% of sampled images (min 3)
# Descriptor index for the shortlist (FLANN LSH over every stored ORB descriptor; model card A3 stage 1).
LSH_PARAMS = dict(algorithm=6, table_number=8, key_size=20, multi_probe_level=0)
THUMB_SIDE = 320              # thumbnail longest side, px
THUMB_QUALITY = 80            # thumbnail JPEG quality

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY,
    file TEXT, source_url TEXT, outlet TEXT, published TEXT,
    title TEXT, description TEXT,
    phash TEXT, dhash TEXT, width INTEGER, height INTEGER,
    status TEXT DEFAULT 'unconfirmed', reviewer TEXT, verdict TEXT,
    added_at TEXT
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""

META_FIELDS = ["source_url", "outlet", "published", "title", "description"]


@dataclass
class Item:
    id: int
    phash: str
    dhash: str
    width: int
    height: int
    meta: dict


def make_thumbnail(img: np.ndarray, side: int = THUMB_SIDE) -> np.ndarray:
    h, w = img.shape[:2]
    scale = side / max(h, w)
    if scale >= 1:
        return img
    return cv2.resize(img, (max(1, round(w * scale)), max(1, round(h * scale))), interpolation=cv2.INTER_AREA)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Archive:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        (self.root / "features").mkdir(parents=True, exist_ok=True)
        (self.root / "thumbs").mkdir(exist_ok=True)
        self.db = ThreadDB(self.root / "archive.db", row_factory=sqlite3.Row)
        self.db.executescript(SCHEMA)
        self._items: list[Item] | None = None
        self._feat_cache: dict[int, tuple[np.ndarray, np.ndarray]] = {}
        self._index: tuple[cv2.FlannBasedMatcher, np.ndarray] | None = None
        self._index_lock = threading.Lock()
        bp = self.root / "boilerplate.npz"
        self.boilerplate = np.load(bp)["des"] if bp.exists() else np.zeros((0, 32), np.uint8)

    # ---------- building ----------
    def build_from_manifest(self, manifest: str | Path, images_dir: str | Path, verbose=True) -> int:
        """Manifest CSV columns: file, source_url, outlet, published, title, description."""
        images_dir = Path(images_dir)
        with open(manifest, newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        prepared = []
        for i, row in enumerate(rows):
            try:
                img = normalise(load_image(images_dir / row["file"]))
            except ValueError as e:
                print("skip:", e)
                continue
            pts, des = orb_features(img)
            prepared.append((row, img, pts, des))
            if verbose and (i + 1) % 100 == 0:
                print(f"  features {i + 1}/{len(rows)}")

        self.boilerplate = self._find_boilerplate([p[3] for p in prepared])
        np.savez_compressed(self.root / "boilerplate.npz", des=self.boilerplate)
        if verbose:
            print(f"  boilerplate descriptors: {len(self.boilerplate)}")

        for row, img, pts, des in prepared:
            self._insert(row, img, pts, des)
        self.db.execute("INSERT OR REPLACE INTO meta VALUES ('updated_at', ?)", (_now(),))
        self.db.commit()
        self._items, self._index = None, None
        return len(prepared)

    def add_item(self, img: np.ndarray, meta: dict, reviewer: str, status="confirmed") -> int:
        """Add one item later (e.g. a reviewer-confirmed upload). Uses the stored boilerplate bank."""
        img = normalise(img)
        pts, des = orb_features(img)
        try:
            item_id = self._insert({**meta, "file": meta.get("file", "")}, img, pts, des,
                                   status=status, reviewer=reviewer)
        except Exception:
            self.db.rollback()           # an open write would lock the database for the other threads
            raise
        self.db.execute("INSERT OR REPLACE INTO meta VALUES ('updated_at', ?)", (_now(),))
        self.db.commit()
        self._items, self._index = None, None
        return item_id

    def _insert(self, row, img, pts, des, status="unconfirmed", reviewer=None) -> int:
        self.db.execute("DELETE FROM meta WHERE key='sample'")
        keep = self._not_boilerplate(des)
        pts, des = pts[keep], des[keep]
        h, w = img.shape[:2]
        cur = self.db.execute(
            "INSERT INTO items (file, source_url, outlet, published, title, description,"
            " phash, dhash, width, height, status, reviewer, added_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (row.get("file"), *[row.get(f, "") for f in META_FIELDS],
             phash(img), dhash(img), w, h, status, reviewer, _now()),
        )
        item_id = cur.lastrowid
        np.savez_compressed(self.root / "features" / f"{item_id}.npz", pts=pts, des=des)
        self._write_thumbnail(item_id, img)
        return item_id

    # ---------- sample archives ----------
    def mark_sample(self) -> None:
        """Record that this archive holds only the openly licensed sample photos (eri.demo). Adding anything else
        later removes the mark, and with it guest access."""
        self.db.execute("INSERT OR REPLACE INTO meta VALUES ('sample', '1')")
        self.db.commit()

    @property
    def is_sample(self) -> bool:
        return self.db.execute("SELECT 1 FROM meta WHERE key='sample' AND value='1'").fetchone() is not None

    # ---------- thumbnails ----------
    def thumbnail_path(self, item_id: int) -> Path:
        return self.root / "thumbs" / f"{item_id}.jpg"

    def _write_thumbnail(self, item_id: int, img: np.ndarray) -> None:
        ok, buf = cv2.imencode(".jpg", make_thumbnail(img), [cv2.IMWRITE_JPEG_QUALITY, THUMB_QUALITY])
        if ok:
            self.thumbnail_path(item_id).write_bytes(buf.tobytes())

    def backfill_thumbnails(self, images_dir: str | Path) -> dict[str, int]:
        """Write a thumbnail for every item that has none, from the image it was built from
        (`file`, relative to images_dir). Items whose image is gone are counted, not failed."""
        images_dir = Path(images_dir)
        counts = {"written": 0, "already": 0, "missing_image": 0}
        for it in self.items():
            if self.thumbnail_path(it.id).exists():
                counts["already"] += 1
                continue
            try:
                img = load_image(images_dir / it.meta["file"]) if it.meta.get("file") else None
            except (ValueError, OSError):        # unreadable or deleted source image
                img = None
            if img is None:
                counts["missing_image"] += 1
                continue
            self._write_thumbnail(it.id, normalise(img))
            counts["written"] += 1
        return counts

    def _find_boilerplate(self, all_des: list[np.ndarray]) -> np.ndarray:
        """Descriptors that recur in many different images: logos, frames, verdict stamps."""
        idx = [i for i, d in enumerate(all_des) if len(d)]
        if len(idx) < 4:
            return np.zeros((0, 32), np.uint8)
        sample = random.Random(0).sample(idx, min(BOILERPLATE_SAMPLE, len(idx)))
        stacked = np.vstack([all_des[i] for i in sample])
        owner = np.concatenate([np.full(len(all_des[i]), n) for n, i in enumerate(sample)])
        min_imgs = max(3, math.ceil(BOILERPLATE_MIN_FRAC * len(sample)))
        bf = cv2.BFMatcher(cv2.NORM_HAMMING)
        k = min(len(stacked), max(min_imgs * 4, 20))
        frequent = []
        for n, i in enumerate(sample):
            for qi, ms in enumerate(bf.knnMatch(all_des[i], stacked, k=k)):
                others = {owner[m.trainIdx] for m in ms
                          if m.distance <= BOILERPLATE_DIST and owner[m.trainIdx] != n}
                if len(others) + 1 >= min_imgs:
                    frequent.append(all_des[i][qi])
        return np.array(frequent, np.uint8).reshape(-1, 32)

    def _not_boilerplate(self, des: np.ndarray) -> np.ndarray:
        if not len(des) or not len(self.boilerplate):
            return np.ones(len(des), bool)
        bf = cv2.BFMatcher(cv2.NORM_HAMMING)
        dists = np.array([m[0].distance if m else 999 for m in bf.knnMatch(des, self.boilerplate, k=1)])
        return dists > BOILERPLATE_DIST

    # ---------- reading ----------
    def items(self) -> list[Item]:
        if self._items is None:
            rows = self.db.execute("SELECT * FROM items").fetchall()
            # The reviewer-written `verdict` column (datasheet) stays in the DB but is never put in
            # item meta, so it cannot reach a tool report (AGENTS.md rule 1).
            self._items = [Item(r["id"], r["phash"], r["dhash"], r["width"], r["height"],
                                {k: r[k] for k in ["file", *META_FIELDS, "status", "reviewer"]})
                           for r in rows]
        return self._items

    def features(self, item_id: int) -> tuple[np.ndarray, np.ndarray]:
        if item_id not in self._feat_cache:
            f = np.load(self.root / "features" / f"{item_id}.npz")
            self._feat_cache[item_id] = (f["pts"], f["des"])
        return self._feat_cache[item_id]

    def descriptor_votes(self, des: np.ndarray, k: int, max_dist: int) -> dict[int, int]:
        """For each query descriptor, its k approximate nearest archive descriptors (LSH); every item
        owning one within max_dist gets one vote. Returns {item_id: votes}. Built on first use, then
        cached until the archive changes."""
        with self._index_lock:
            if self._index is None:
                items = self.items()
                feats = [self.features(it.id)[1] for it in items]
                owner = np.concatenate([np.full(len(d), it.id) for d, it in zip(feats, items, strict=True)] or [[]])
                matcher = cv2.FlannBasedMatcher(LSH_PARAMS, dict(checks=32))
                if len(owner):
                    matcher.add([np.vstack(feats)])
                    matcher.train()
                self._index = (matcher, owner.astype(np.int64))
            matcher, owner = self._index
            if not len(owner) or len(des) == 0:
                return {}
            pairs = matcher.knnMatch(des, k=k)
        votes: dict[int, int] = {}
        for ms in pairs:
            seen = {int(owner[m.trainIdx]) for m in ms if m.distance <= max_dist}
            for o in seen:
                votes[o] = votes.get(o, 0) + 1
        return votes

    def updated_at(self) -> str | None:
        r = self.db.execute("SELECT value FROM meta WHERE key='updated_at'").fetchone()
        return r[0] if r else None

    def __len__(self) -> int:
        return len(self.items())
