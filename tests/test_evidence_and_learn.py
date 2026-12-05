"""Thumbnails, matched point pairs, eval baseline + Wilson intervals, and the learn step
(confirm adds the submitted image to the archive). Synthetic images and temp folders only."""
from __future__ import annotations

import importlib
import sqlite3

import cv2
import pytest
from fastapi.testclient import TestClient

from eri.cli import main as cli_main
from eri.matcher.archive import THUMB_SIDE, Archive
from eri.matcher.features import load_image
from eri.matcher.match import match
from eval.degrade import degrade
from eval.run_eval import evaluate, hash_rank, wilson

from .synthetic import make_dataset, scene


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("data")
    manifest, images, negs = make_dataset(root, n_archive=8, n_neg=3)
    arch = Archive(root / "archive")
    arch.build_from_manifest(manifest, images, verbose=False)
    return arch, images, negs


# ---------- thumbnails ----------
def test_every_built_item_has_a_small_jpeg_thumbnail(built):
    arch, _, _ = built
    for it in arch.items():
        p = arch.thumbnail_path(it.id)
        assert p.read_bytes()[:3] == b"\xff\xd8\xff"            # JPEG
        h, w = cv2.imread(str(p)).shape[:2]
        assert max(h, w) == THUMB_SIDE                           # synthetic scenes are 640x480


def test_backfill_writes_only_missing_thumbnails(tmp_path):
    manifest, images, _ = make_dataset(tmp_path, n_archive=4, n_neg=0)
    arch = Archive(tmp_path / "archive")
    arch.build_from_manifest(manifest, images, verbose=False)
    items = arch.items()
    for it in items[:3]:                                         # an archive built before thumbnails
        arch.thumbnail_path(it.id).unlink()
    (images / items[2].meta["file"]).unlink()                    # one source image is gone
    c = arch.backfill_thumbnails(images)
    assert c == {"written": 2, "already": 1, "missing_image": 1}
    assert all(arch.thumbnail_path(it.id).exists() for it in (items[0], items[1], items[3]))
    assert not arch.thumbnail_path(items[2].id).exists()


def test_thumbs_cli(tmp_path, capsys):
    manifest, images, _ = make_dataset(tmp_path, n_archive=2, n_neg=0)
    arch = Archive(tmp_path / "archive")
    arch.build_from_manifest(manifest, images, verbose=False)
    arch.thumbnail_path(arch.items()[0].id).unlink()
    cli_main(["thumbs", "--images", str(images), "--archive", str(tmp_path / "archive")])
    assert "Thumbnails written: 1, already present: 1" in capsys.readouterr().out


# ---------- matched point pairs ----------
def _top(arch, images, target, name):
    rep = match(arch, degrade(load_image(images / target.meta["file"]), name))
    c = rep["candidates"][0]
    assert c["item_id"] == target.id and c["label"] == "strong"
    return c


def test_candidates_carry_one_point_pair_per_inlier(built):
    arch, images, _ = built
    c = _top(arch, images, arch.items()[3], "caption")
    assert len(c["points"]) == c["inliers"]
    assert all(len(p) == 4 and all(0 <= v <= 1 for v in p) for p in c["points"])


def test_point_pairs_line_up_for_a_rescaled_copy(built):
    arch, images, _ = built
    c = _top(arch, images, arch.items()[1], "half")
    # Half size keeps proportions, so each pair sits at the same place in both pictures.
    assert all(abs(qx - ax) < 0.02 and abs(qy - ay) < 0.02 for qx, qy, ax, ay in c["points"])


def test_point_pairs_are_mapped_back_for_a_mirrored_copy(built):
    arch, images, _ = built
    c = _top(arch, images, arch.items()[2], "mirror")
    assert c["mirrored"]
    # Points are on the image as submitted (mirrored), so x is flipped relative to the archive image.
    assert all(abs(qx - (1 - ax)) < 0.02 and abs(qy - ay) < 0.02 for qx, qy, ax, ay in c["points"])


# ---------- eval: Wilson intervals and hash-only baseline ----------
def test_wilson_interval_known_values():
    assert wilson(0, 0) is None
    assert wilson(5, 10) == pytest.approx([0.2366, 0.7634], abs=1e-4)
    assert wilson(30, 30) == pytest.approx([0.8865, 1.0], abs=1e-4)
    assert wilson(0, 181) == pytest.approx([0.0, 0.0208], abs=1e-4)
    lo, hi = wilson(8, 181)
    assert lo < 8 / 181 < hi


def test_hash_baseline_finds_jpeg_copy_but_not_a_heavy_crop(built):
    arch, images, _ = built
    target = arch.items()[4]
    original = load_image(images / target.meta["file"])
    assert hash_rank(arch, degrade(original, "jpeg35"))[0][0] == target.id
    assert target.id not in [i for i, _ in hash_rank(arch, degrade(original, "crop70"))]


def test_eval_reports_intervals_baseline_and_all_row(built):
    arch, images, negs = built
    res = evaluate(arch, images, negs, limit=2)
    all_row = res["degradations"]["all"]
    assert all_row["n"] == 2 * 8
    lo, hi = all_row["recall@1_ci"]
    assert lo <= all_row["recall@1"] <= hi
    base = res["baseline"]["degradations"]
    assert set(base) == set(res["degradations"])
    assert base["jpeg35"]["recall@1"] == 1.0
    assert base["all"]["recall@1"] <= all_row["recall@1"]
    neg = res["negatives"]
    assert neg["false_strong_rate_ci"][0] == 0.0
    assert "baseline_false_match_rate" in neg and neg["baseline_false_match_rate_ci"] is not None


# ---------- learn step through the API ----------
KEY = {"X-API-Key": "key-a"}


@pytest.fixture
def api(tmp_path, monkeypatch):
    manifest, images, _ = make_dataset(tmp_path, n_archive=6, n_neg=0)
    Archive(tmp_path / "archive").build_from_manifest(manifest, images, verbose=False)
    monkeypatch.setenv("ERI_ARCHIVE", str(tmp_path / "archive"))
    monkeypatch.setenv("ERI_UPLOADS", str(tmp_path / "uploads"))
    monkeypatch.setenv("ERI_REVIEWER_KEYS", "amina:key-a,bayo:key-b")
    import eri.api.main as mod
    mod = importlib.reload(mod)
    return mod, TestClient(mod.app), images


def _submit(client, img) -> dict:
    ok, buf = cv2.imencode(".png", img)
    assert ok
    r = client.post("/submit", files={"file": ("q.png", buf.tobytes(), "image/png")}, headers=KEY)
    assert r.status_code == 200
    return r.json()


def _audit(mod) -> list[tuple]:
    db = sqlite3.connect(mod.archive.root / "archive.db")
    return db.execute("SELECT reviewer, report_id, item_id, decision, note FROM audit_log ORDER BY id").fetchall()


def test_confirm_adds_the_submitted_image_under_the_reviewer_name(api):
    mod, client, _ = api
    rep = _submit(client, degrade(scene(3), "whatsapp"))
    top = rep["candidates"][0]
    before = len(mod.archive)
    r = client.post(f"/reports/{rep['id']}/decision", headers=KEY,
                    json={"item_id": top["item_id"], "decision": "confirm"})
    assert r.status_code == 200
    added = r.json()["added_item_id"]
    assert len(mod.archive) == before + 1
    new = next(it for it in mod.archive.items() if it.id == added)
    assert new.meta["reviewer"] == "amina" and new.meta["status"] == "confirmed"
    assert new.meta["source_url"] == top["meta"]["source_url"]
    assert mod.archive.thumbnail_path(added).exists()
    log = _audit(mod)
    assert [(row[0], row[3]) for row in log] == [("amina", "confirm"), ("amina", "archive_add")]
    assert log[1][2] == added and log[1][1] == rep["id"]
    assert client.get(f"/reports/{rep['id']}", headers=KEY).json()["added_item_id"] == added
    # The archive learned: the same copy now finds the added item as an exact match.
    again = _submit(client, degrade(scene(3), "whatsapp"))
    assert again["archive_size"] == before + 1
    assert added in [c["item_id"] for c in again["candidates"] if c["label"] == "strong"]


def test_reject_adds_nothing(api):
    mod, client, _ = api
    rep = _submit(client, degrade(scene(2), "caption"))
    before = len(mod.archive)
    r = client.post(f"/reports/{rep['id']}/decision", headers=KEY,
                    json={"item_id": rep["candidates"][0]["item_id"], "decision": "reject", "note": "different"})
    assert r.status_code == 200 and r.json()["added_item_id"] is None
    assert len(mod.archive) == before
    assert [row[3] for row in _audit(mod)] == ["reject"]


def test_second_decision_is_refused_and_adds_nothing(api):
    mod, client, _ = api
    rep = _submit(client, degrade(scene(1), "jpeg35"))
    body = {"item_id": rep["candidates"][0]["item_id"], "decision": "confirm"}
    assert client.post(f"/reports/{rep['id']}/decision", headers=KEY, json=body).status_code == 200
    size = len(mod.archive)
    r = client.post(f"/reports/{rep['id']}/decision", headers=KEY, json=body)
    assert r.status_code == 409 and "amina" in r.json()["detail"]
    r = client.post(f"/reports/{rep['id']}/decision", headers={"X-API-Key": "key-b"}, json=body)
    assert r.status_code == 403          # only the reviewer who submitted may decide
    assert len(mod.archive) == size
    assert [row[3] for row in _audit(mod)] == ["confirm", "archive_add"]


def test_confirm_after_upload_deleted_records_nothing(api):
    mod, client, _ = api
    rep = _submit(client, degrade(scene(4), "half"))
    (mod.UPLOADS / f"{rep['id']}.bin").unlink()                   # what eri.retention does after 24 h
    r = client.post(f"/reports/{rep['id']}/decision", headers=KEY,
                    json={"item_id": rep["candidates"][0]["item_id"], "decision": "confirm"})
    assert r.status_code == 410
    assert _audit(mod) == []
    assert client.get(f"/reports/{rep['id']}", headers=KEY).json()["status"] == "unconfirmed"


def test_confirm_uses_a_saved_upload(api):
    mod, client, _ = api
    rep = _submit(client, degrade(scene(5), "half"))
    (mod.UPLOADS / "saved").mkdir()
    (mod.UPLOADS / f"{rep['id']}.bin").rename(mod.UPLOADS / "saved" / f"{rep['id']}.bin")
    r = client.post(f"/reports/{rep['id']}/decision", headers=KEY,
                    json={"item_id": rep["candidates"][0]["item_id"], "decision": "confirm"})
    assert r.status_code == 200 and r.json()["added_item_id"]


def test_thumbnail_endpoint(api):
    mod, client, _ = api
    item = mod.archive.items()[0].id
    assert client.get(f"/items/{item}/thumbnail").status_code == 401
    r = client.get(f"/items/{item}/thumbnail", headers=KEY)
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert client.get("/items/99999/thumbnail", headers=KEY).status_code == 404
