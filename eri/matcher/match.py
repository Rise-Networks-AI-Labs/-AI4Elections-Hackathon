"""Query the archive. Implements model card section A3.

Stage 1  shortlist: archives above SHORTLIST_FROM items are cut to the SHORTLIST items with the most
         ORB descriptor votes (FLANN LSH index), plus every item within MAX_HASH_DIST and the
         HASH_KEEP nearest by pHash/dHash. Smaller archives are checked in full.
Stage 2  ORB + ratio test + RANSAC homography on candidates
         spread check: inliers must cover >= 8% of the archive image
         mirror search: query is also tried flipped
Labels   strong / possible / not_found. No combined "fake score".
Points   every candidate carries its RANSAC inlier pairs [qx, qy, ax, ay] as fractions (0-1) of the
         submitted image and of the archive image, so a review screen can draw the matched points on
         both pictures at any size. For a mirrored match, qx is already mapped back to the image as
         submitted.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

import cv2
import numpy as np

from ..wording import strip_verdict
from .archive import Archive
from .features import normalise, orb_features
from .hashing import dhash, hamming, phash

STRONG_INLIERS = 25
POSSIBLE_INLIERS = 12
MIN_SPREAD = 0.08
MAX_HASH_DIST = 8
RATIO = 0.75
RANSAC_PX = 5.0
SHORTLIST_FROM = 100   # archives up to this size: ORB against every item
SHORTLIST = 30         # above it: the items with the most descriptor votes ...
HASH_KEEP = 5          # ... plus the nearest by hash, plus any item within MAX_HASH_DIST
VOTE_K, VOTE_MAX_DIST = 3, 64

LABEL_RANK = {"strong": 0, "possible": 1, "not_found": 2}


@dataclass
class Candidate:
    item_id: int
    label: str
    inliers: int
    spread: float
    hash_distance: int
    mirrored: bool
    meta: dict
    points: list[list[float]] = field(default_factory=list)


def _for_report(c: Candidate) -> dict:
    """Candidate as shown in a report. Outlet verdict labels ('False!', 'FACT-CHECK:', '..., misleading')
    are stripped from title and description so no report carries a verdict (AGENTS.md rule 1)."""
    d = asdict(c)
    d["meta"] = {**d["meta"], **{k: strip_verdict(d["meta"][k]) for k in ("title", "description")
                                 if d["meta"].get(k)}}
    return d


def _label(inliers: int, spread: float, hash_dist: int) -> str:
    if inliers >= STRONG_INLIERS and spread >= MIN_SPREAD:
        return "strong"
    if (inliers >= POSSIBLE_INLIERS and spread >= MIN_SPREAD) or hash_dist <= MAX_HASH_DIST:
        return "possible"
    return "not_found"


def _plausible(H: np.ndarray) -> bool:
    """Reject degenerate homographies that RANSAC fits to random points.
    Real re-shares are crops, rescales, small rotations and mild perspective
    (phone photo of a screen). Flips are handled by the mirror search instead."""
    H = H / H[2, 2]
    det = np.linalg.det(H[:2, :2])
    if det <= 0:                       # orientation flip
        return False
    if not (1 / 16 <= det <= 16):      # area scale between 1/16x and 16x
        return False
    if abs(H[2, 0]) > 0.002 or abs(H[2, 1]) > 0.002:   # strong perspective
        return False
    sx, sy = np.linalg.norm(H[:2, 0]), np.linalg.norm(H[:2, 1])
    return 0.33 <= sx / sy <= 3       # no extreme stretching in one direction


def _geometric(q_pts, q_des, a_pts, a_des, a_w, a_h) -> tuple[int, float, np.ndarray, np.ndarray]:
    """Inlier count, spread, and the inlier points (query, archive) in pixels."""
    none = np.zeros((0, 2), np.float32)
    if len(q_des) < 2 or len(a_des) < 2:
        return 0, 0.0, none, none
    pairs = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(q_des, a_des, k=2)
    good, used = [], set()
    for p in pairs:
        if len(p) == 2 and p[0].distance < RATIO * p[1].distance and p[0].trainIdx not in used:
            used.add(p[0].trainIdx)
            good.append(p[0])
    if len(good) < 8:
        return 0, 0.0, none, none
    src = q_pts[[m.queryIdx for m in good]].reshape(-1, 1, 2)
    dst = a_pts[[m.trainIdx for m in good]].reshape(-1, 1, 2)
    H, mask = cv2.findHomography(src, dst, cv2.RANSAC, RANSAC_PX)
    if H is None or mask is None or not _plausible(H):
        return 0, 0.0, none, none
    keep = mask.ravel().astype(bool)
    q_in, inlier_pts = src[keep].reshape(-1, 2), dst[keep].reshape(-1, 2)
    if len(inlier_pts) < 3:
        return len(inlier_pts), 0.0, q_in, inlier_pts
    hull_area = cv2.contourArea(cv2.convexHull(inlier_pts))
    return len(inlier_pts), float(hull_area / (a_w * a_h)), q_in, inlier_pts


def _point_pairs(q_in, a_in, q_w, q_h, a_w, a_h, mirrored: bool) -> list[list[float]]:
    """[qx, qy, ax, ay] as fractions of each image's width/height; mirrored query x mapped back."""
    pairs = []
    for (qx, qy), (ax, ay) in zip(q_in.tolist(), a_in.tolist(), strict=True):
        fx = qx / q_w
        pairs.append([round(1 - fx if mirrored else fx, 4), round(qy / q_h, 4),
                      round(ax / a_w, 4), round(ay / a_h, 4)])
    return pairs


def _shortlist(archive: Archive, scored: list, des: np.ndarray) -> list:
    votes = archive.descriptor_votes(des, VOTE_K, VOTE_MAX_DIST)
    by_votes = sorted(votes, key=lambda i: -votes[i])[:SHORTLIST]
    by_hash = sorted(scored, key=lambda s: s[0])
    keep = set(by_votes) | {it.id for hd, it in by_hash[:HASH_KEEP]} | {
        it.id for hd, it in by_hash if hd <= MAX_HASH_DIST}
    return [s for s in scored if s[1].id in keep]


def match(archive: Archive, img: np.ndarray, top: int = 5) -> dict:
    q = normalise(img)
    items = archive.items()
    best: dict[int, Candidate] = {}

    q_h, q_w = q.shape[:2]
    for variant, mirrored in ((q, False), (cv2.flip(q, 1), True)):
        ph, dh = phash(variant), dhash(variant)
        pts, des = orb_features(variant)
        scored = [(min(hamming(ph, it.phash), hamming(dh, it.dhash)), it) for it in items]
        if len(scored) > SHORTLIST_FROM:
            scored = _shortlist(archive, scored, des)
        for hd, it in scored:
            a_pts, a_des = archive.features(it.id)
            inl, spread, q_in, a_in = _geometric(pts, des, a_pts, a_des, it.width, it.height)
            cand = Candidate(it.id, _label(inl, spread, hd), inl, round(spread, 3), hd, mirrored, it.meta,
                             _point_pairs(q_in, a_in, q_w, q_h, it.width, it.height, mirrored))
            prev = best.get(it.id)
            if prev is None or (LABEL_RANK[cand.label], -cand.inliers) < (LABEL_RANK[prev.label], -prev.inliers):
                best[it.id] = cand

    ranked = sorted(best.values(), key=lambda c: (LABEL_RANK[c.label], -c.inliers, c.hash_distance))[:top]
    overall = ranked[0].label if ranked else "not_found"
    n = len(items)
    if overall == "not_found":
        summary = f"Not found in archive of {n} items. This does not mean the item is new or authentic."
    else:
        m = ranked[0].meta
        summary = (f"{'Seen before' if overall == 'strong' else 'Possibly seen before'}: "
                   f"{m.get('outlet') or 'unknown outlet'}, {m.get('published') or 'unknown date'}.")
    return {
        "label": overall,
        "summary": summary,
        "archive_size": n,
        "archive_updated_at": archive.updated_at(),
        "candidates": [_for_report(c) for c in ranked],
        "note": "This tool reports evidence. A person decides.",
    }
