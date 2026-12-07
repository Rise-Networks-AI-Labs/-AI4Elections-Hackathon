"""Turn stored reports into what the templates show. Pure functions, no FastAPI, so they test anywhere.

Wording rules (AGENTS.md 1-3) are applied here: labels are only strong / possible / not_found, every signal is
shown on its own, titles and descriptions pass through strip_verdict again, and every report view carries the
archive (or known-claims) size, its last-updated date, the top 5 candidates and the note.
"""
from __future__ import annotations

import math
from datetime import datetime
from urllib.parse import urlparse

from ..wording import strip_verdict

NOTE = "This tool reports evidence. A person decides."
LABELS = ("strong", "possible", "not_found")
MAX_POINTS = 12          # drawn on the side-by-side view, picked spread out
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def nice_date(value: str | None) -> str:
    """'2022-07-17' or an ISO timestamp -> '17 Jul 2022'. Anything else is returned unchanged."""
    if not value:
        return ""
    try:
        d = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return str(value)
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def nice_time(value: str | None) -> str:
    """ISO timestamp -> '17 Jul 2022, 14:05' (UTC, as stored)."""
    try:
        d = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return str(value or "")
    return f"{nice_date(value)}, {d:%H:%M}"


def safe_url(url: str | None) -> str:
    """Only http(s) links reach a page."""
    if not url:
        return ""
    p = urlparse(str(url).strip())
    return p.geturl() if p.scheme in ("http", "https") and p.netloc else ""


def _source_link(url: str) -> str:
    """The text key for an item's link. Sample archive items (eri.demo) are photo pages, not fact-checks."""
    return "open_photo" if urlparse(url).hostname == "commons.wikimedia.org" else "open_source"


def label_of(value: str | None) -> str:
    return value if value in LABELS else "not_found"


def spread_points(points: list[list[float]], k: int = MAX_POINTS) -> list[dict]:
    """Up to k point pairs, chosen far apart on the archive image so the numbers don't pile up.

    Each pair is [qx, qy, ax, ay] as fractions (0-1) of the submitted image and the archive image. The
    result is numbered from 1 in left-to-right reading order of the archive image."""
    pts = [p for p in points or [] if len(p) == 4 and all(isinstance(v, int | float) for v in p)]
    pts = [[min(1.0, max(0.0, float(v))) for v in p] for p in pts]
    if not pts:
        return []
    chosen = [0]
    dist = [math.dist(p[2:], pts[0][2:]) for p in pts]
    while len(chosen) < min(k, len(pts)):
        i = max(range(len(pts)), key=lambda j: dist[j])
        if dist[i] <= 0:
            break
        chosen.append(i)
        dist = [min(dist[j], math.dist(pts[j][2:], pts[i][2:])) for j in range(len(pts))]
    picked = sorted((pts[i] for i in chosen), key=lambda p: (round(p[3] * 4), p[2]))
    return [{"n": n, "qx": round(p[0] * 100, 2), "qy": round(p[1] * 100, 2),
             "ax": round(p[2] * 100, 2), "ay": round(p[3] * 100, 2)} for n, p in enumerate(picked, 1)]


def _status(report: dict) -> str:
    s = report.get("status", "unconfirmed")
    return s if s in ("confirmed", "rejected") else "unconfirmed"


def _decision(report: dict, cands: list[dict], key: str, chosen, t) -> dict:
    """The decision on a report, if any. `key`/`chosen` say which candidate was confirmed."""
    status = _status(report)
    who = report.get("decided_by", "")
    text, n = "", None
    if status == "rejected":
        text = t("decided_reject", who=who)
    elif status == "confirmed":
        n = next((c["n"] for c in cands if chosen is not None and c[key] == chosen), None)
        text = t("decided_confirm", who=who, n=n) if n else t("status_confirmed", who=who) + "."
    return {"status": status, "who": who, "text": text, "n": n, "added_item_id": report.get("added_item_id")}


def _shown(cands: list[dict], best: dict | None, decision: dict, open_n: int | None) -> dict | None:
    """The candidate opened on the page: the one asked for (?c=N), else the confirmed one, else the best.
    Only strong and possible candidates open; not_found ones stay as rows with their signals."""
    for n in (open_n, decision["n"]):
        c = next((c for c in cands if c["n"] == n and c["label"] != "not_found"), None)
        if c:
            return c
    return best


def image_view(rid: str, report: dict, submitter: str, viewer: str, t, open_n: int | None = None) -> dict:
    """Template context for an image report."""
    label = label_of(report.get("label"))
    cands = []
    for n, c in enumerate(report.get("candidates", [])[:5], 1):
        meta = c.get("meta") or {}
        outlet = meta.get("outlet") or t("unknown_outlet")
        date = nice_date(meta.get("published")) or t("unknown_date")
        cands.append({
            "n": n,
            "item_id": c.get("item_id"),
            "label": label_of(c.get("label")),
            "inliers": int(c.get("inliers") or 0),
            "spread": f"{round(float(c.get('spread') or 0) * 100)}%",
            "hash_distance": c.get("hash_distance"),
            "mirrored": bool(c.get("mirrored")),
            "outlet": outlet,
            "date": date,
            "title": strip_verdict(meta.get("title") or ""),
            "source_url": safe_url(meta.get("source_url")),
            "source_link": _source_link(meta.get("source_url") or ""),
            "points": spread_points(c.get("points") or []),
            "points_total": len(c.get("points") or []),
        })
    best = cands[0] if cands and cands[0]["label"] != "not_found" else None
    if label == "not_found":
        summary = t("summary_not_found_image", n=report.get("archive_size", 0))
    else:
        where = f"{best['outlet']}, {best['date']}" if best else t("unknown_outlet")
        summary = t(f"summary_{label}_image", where=where)
    decision = _decision(report, cands, "item_id", report.get("confirmed_item_id"), t)
    shown = _shown(cands, best, decision, open_n)
    return {
        "kind": "image",
        "id": rid,
        "label": label,
        "summary": summary,
        "size_line": t("archive_searched", n=report.get("archive_size", 0),
                       date=nice_date(report.get("archive_updated_at")) or t("unknown_date")),
        "seconds": report.get("seconds"),
        "submitter": submitter,
        "is_owner": viewer == submitter,
        "candidates": cands,
        "best": best,
        "shown": shown,
        "others": [c for c in cands if c is not shown],
        "decision": decision,
        "note": report.get("note") or NOTE,
    }


def claim_view(rid: str, report: dict, submitter: str, viewer: str, t, open_n: int | None = None) -> dict:
    """Template context for a claim (text) report."""
    label = label_of(report.get("label"))
    cands = []
    for n, c in enumerate(report.get("candidates", [])[:5], 1):
        cands.append({
            "n": n,
            "family_id": c.get("family_id", ""),
            "label": label_of(c.get("label")),
            "text": strip_verdict(c.get("text") or ""),
            "meaning": c.get("meaning_similarity"),
            "wording": c.get("wording_similarity"),
            "fact_check_url": safe_url(c.get("fact_check_url")),
        })
    best = cands[0] if cands and cands[0]["label"] != "not_found" else None
    if label == "not_found":
        summary = t("summary_not_found_claim", n=report.get("known_claims", 0))
    else:
        summary = t(f"headline_{label}_claim", family=best["family_id"])   # the claim text is quoted below
    method = t("method_main") if report.get("method", "").startswith("meaning") else t("method_baseline")
    decision = _decision(report, cands, "family_id", report.get("decided_family_id"), t)
    shown = _shown(cands, best, decision, open_n)
    return {
        "kind": "claim",
        "id": rid,
        "label": label,
        "summary": summary,
        "size_line": t("claims_searched", n=report.get("known_claims", 0),
                       source=report.get("known_claims_source", ""),
                       date=nice_date(report.get("known_claims_updated_at")) or t("unknown_date")),
        "method": method,
        "seconds": report.get("seconds"),
        "submitter": submitter,
        "is_owner": viewer == submitter,
        "candidates": cands,
        "best": best,
        "shown": shown,
        "others": [c for c in cands if c is not shown],
        "decision": decision,
        "note": report.get("note") or NOTE,
    }


def report_view(rid: str, report: dict, submitter: str, viewer: str, t, open_n: int | None = None) -> dict:
    return (claim_view if report.get("kind") == "claim" else image_view)(
        rid, report, submitter, viewer, t, open_n)


def list_row(rid: str, submitter: str, created_at: str, report: dict, t) -> dict:
    """One row of the Reports list. A not_found report has nothing to decide, so it never waits for a decision."""
    kind = "claim" if report.get("kind") == "claim" else "image"
    label = label_of(report.get("label"))
    status = _status(report)
    who = report.get("decided_by", "")
    cands = report.get("candidates") or []
    top = cands[0] if cands else {}
    if kind == "image":
        meta = top.get("meta") or {}
        where = (f"{meta.get('outlet') or t('unknown_outlet')}, {nice_date(meta.get('published')) or t('unknown_date')}"
                 if label != "not_found" else t("summary_not_found_image", n=report.get("archive_size", 0)))
    else:
        where = (f"{t('known_claim', family=top.get('family_id', ''))}: {strip_verdict(top.get('text') or '')}"
                 if label != "not_found" else t("summary_not_found_claim", n=report.get("known_claims", 0)))
    if status == "unconfirmed" and label == "not_found":
        status = "none"
    status_text = {"none": t("label_not_found"), "unconfirmed": t("status_open"),
                   "confirmed": t("status_confirmed", who=who), "rejected": t("status_rejected", who=who)}[status]
    return {"id": rid, "kind": kind, "label": label, "where": where, "status": status,
            "thumb": top.get("item_id") if kind == "image" and label != "not_found" else None,
            "status_text": status_text, "submitter": submitter, "when": nice_time(created_at)}


FILTERS = {"all": None, "open": "unconfirmed", "confirmed": "confirmed", "rejected": "rejected"}


def keep(row: dict, flt: str) -> bool:
    want = FILTERS.get(flt)
    return want is None or row["status"] == want
