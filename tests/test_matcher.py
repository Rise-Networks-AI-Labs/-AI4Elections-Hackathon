import json

import cv2
import pytest

from eri.matcher.archive import Archive
from eri.matcher.features import load_image
from eri.matcher.hashing import dhash, hamming, phash
from eri.matcher.match import match
from eval.degrade import DEGRADATIONS, degrade
from eval.run_eval import evaluate

from .synthetic import make_dataset, scene


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("data")
    manifest, images, negs = make_dataset(root)
    arch = Archive(root / "archive")
    arch.build_from_manifest(manifest, images, verbose=False)
    return arch, images, negs


def test_hashes_stable_under_jpeg():
    img = scene(1)
    _, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 40])
    jpg = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    assert hamming(phash(img), phash(jpg)) <= 8
    assert hamming(dhash(img), dhash(jpg)) <= 8


def test_boilerplate_found(built):
    arch, _, _ = built
    assert len(arch.boilerplate) > 0, "shared logo should be detected as boilerplate"


@pytest.mark.parametrize("name", list(DEGRADATIONS))
def test_each_degradation_matches_original(built, name):
    arch, images, _ = built
    target = arch.items()[3]
    rep = match(arch, degrade(load_image(images / target.meta["file"]), name))
    assert rep["label"] != "not_found", rep["summary"]
    assert rep["candidates"][0]["item_id"] == target.id


def test_negatives_never_strong(built):
    # Look-alike content can land in the 'possible' band (that is what human review is for),
    # but an unrelated image must never be a strong match.
    arch, _, negs = built
    for p in negs.iterdir():
        rep = match(arch, load_image(p))
        assert rep["label"] != "strong", (p.name, rep["candidates"][:1])


def test_report_has_no_verdict_language(built):
    arch, images, _ = built
    rep = match(arch, load_image(images / "a000.png"))
    text = (rep["summary"] + " " + rep["note"]).lower()
    for word in ("fake", "false", "fraud", "genuine", "verified"):
        assert word not in text
    assert rep["note"] == "This tool reports evidence. A person decides."


def test_reviewer_verdict_never_reaches_report(built):
    arch, images, _ = built
    arch.db.execute("UPDATE items SET verdict='False' WHERE file='a000.png'")
    arch._items = None
    try:
        rep = match(arch, load_image(images / "a000.png"))
        assert rep["label"] == "strong"
        for c in rep["candidates"]:
            assert "verdict" not in c["meta"]
        assert "False" not in json.dumps(rep)
    finally:
        arch.db.execute("UPDATE items SET verdict=NULL")
        arch._items = None


def test_outlet_verdict_labels_stripped_from_report(built):
    """Outlet headlines often start with their verdict ('False!', 'FACT-CHECK:'). Reports never show it."""
    arch, images, _ = built
    arch.db.execute("UPDATE items SET title='False! Old photo of a rally', description='FACT CHECK: Old photo,"
                    " misleading' WHERE file='a000.png'")
    arch._items = None
    try:
        rep = match(arch, load_image(images / "a000.png"))
        top = rep["candidates"][0]["meta"]
        assert top["title"] == "Old photo of a rally" and top["description"] == "Old photo"
        assert "False" not in json.dumps(rep) and "misleading" not in json.dumps(rep)
    finally:
        arch.db.execute("UPDATE items SET title='Synthetic fact-check 0', description='test' WHERE file='a000.png'")
        arch._items = None


def test_eval_sample_is_seeded_and_sized(built):
    arch, images, _ = built
    a = evaluate(arch, images, None, sample=3, seed=1)
    per_slice = {k: v for k, v in a["degradations"].items() if k != "all"}
    assert a["evaluated_items"] == 3 and all(v["n"] == 3 for v in per_slice.values())
    assert a["degradations"]["all"]["n"] == 3 * len(per_slice)
    b = evaluate(arch, images, None, sample=3, seed=1)
    a.pop("seconds_per_query"), b.pop("seconds_per_query")
    assert a == b


def test_eval_runs(built):
    arch, images, negs = built
    res = evaluate(arch, images, negs, limit=3)
    assert res["degradations"]["jpeg35"]["recall@1"] == 1.0
    assert res["negatives"]["false_strong_rate"] == 0.0
    assert res["seconds_per_query"]["queries"] == 3 * len(DEGRADATIONS) + res["negatives"]["n"]


def test_eval_negatives_skip_near_copies_and_read_subfolders(built, tmp_path):
    arch, images, _ = built
    (tmp_path / "outlet").mkdir()
    cv2.imwrite(str(tmp_path / "outlet" / "copy.jpg"), load_image(images / arch.items()[0].meta["file"]))
    cv2.imwrite(str(tmp_path / "outlet" / "other.png"), scene(4242))
    res = evaluate(arch, images, tmp_path, limit=1)["negatives"]
    assert res["n"] == 1 and res["excluded_near_copies"] == 1
    assert set(res["matched_signals"]) == set(res["matched"])


# ---------- descriptor-vote shortlist (large archives) ----------
@pytest.fixture
def force_shortlist(monkeypatch):
    import eri.matcher.match as m
    monkeypatch.setattr(m, "SHORTLIST_FROM", 0)
    monkeypatch.setattr(m, "SHORTLIST", 2)
    monkeypatch.setattr(m, "HASH_KEEP", 1)


@pytest.mark.parametrize("name", list(DEGRADATIONS))
def test_shortlist_keeps_the_original(built, force_shortlist, name):
    arch, images, _ = built
    target = arch.items()[5]
    rep = match(arch, degrade(load_image(images / target.meta["file"]), name))
    assert rep["label"] != "not_found" and rep["candidates"][0]["item_id"] == target.id
    assert rep["archive_size"] == len(arch)          # report still counts the whole archive


def test_shortlist_negatives_never_strong(built, force_shortlist):
    arch, _, negs = built
    for p in negs.iterdir():
        assert match(arch, load_image(p))["label"] != "strong", p.name


def test_descriptor_votes_rank_the_source_first_and_refresh_on_add(tmp_path):
    from eri.matcher.features import normalise, orb_features
    manifest, images, _ = make_dataset(tmp_path, n_archive=6, n_neg=0)
    arch = Archive(tmp_path / "archive")
    arch.build_from_manifest(manifest, images, verbose=False)
    _, des = orb_features(normalise(degrade(scene(2), "crop70")))
    votes = arch.descriptor_votes(des, k=3, max_dist=64)
    assert max(votes, key=votes.get) == arch.items()[2].id
    new_id = arch.add_item(scene(77), {"title": "added later"}, reviewer="test")
    _, des = orb_features(normalise(scene(77)))
    votes = arch.descriptor_votes(des, k=3, max_dist=64)
    assert max(votes, key=votes.get) == new_id
    assert arch.descriptor_votes(des[:0], k=3, max_dist=64) == {}
