"""The sample archive (python -m eri.demo): openly licensed photos, real sources, stamped photos to try."""
from __future__ import annotations

import cv2
import pytest

from eri.demo import MARKER, PHOTOS, TRY, build, credits, is_built
from eri.demo.__main__ import main
from eri.matcher.archive import Archive
from eri.matcher.features import load_image
from eri.matcher.match import match
from eri.web import views
from eri.web.i18n import translator
from eri.wording import has_verdict_word


@pytest.fixture(scope="module")
def sample(tmp_path_factory):
    out = tmp_path_factory.mktemp("demo") / "sample"
    return out, build(out)


def test_every_photo_is_openly_licensed_and_credited():
    rows = credits()
    assert {r["file"] for r in rows} == {p.name for p in PHOTOS.iterdir()}
    for r in rows:
        assert r["licence"].startswith(("CC BY ", "CC BY-SA ", "CC0")), r["file"]
        assert r["licence_url"].startswith("https://creativecommons.org/"), r["file"]
        assert r["author"] and r["author"] in r["outlet"] and r["author"] in r["description"], r["file"]
        assert r["source_url"].startswith("https://commons.wikimedia.org/wiki/File:"), r["file"]
        assert not has_verdict_word(f"{r['title']} {r['description']}"), r["file"]
        data = (PHOTOS / r["file"]).read_bytes()
        assert len(data) < 200_000 and b"Exif" not in data[:4096], r["file"]


def test_build_marks_the_archive_as_a_sample(sample, tmp_path):
    out, archive = sample
    assert len(archive) == 24 and archive.is_sample and Archive(out / "archive").is_sample
    assert is_built(out) and not Archive(tmp_path / "other").is_sample


@pytest.mark.parametrize("name", TRY)
def test_photos_to_try_give_the_expected_result(sample, name):
    out, archive = sample
    report = match(archive, load_image(out / "try" / f"{name}.jpg"))
    best = report["candidates"][0]
    if name == "not-in-archive":
        assert report["label"] == "not_found"
        return
    assert report["label"] == "strong" and best["meta"]["file"] == TRY[name][0]
    assert best["mirrored"] == (name == "flipped")
    assert all(c["label"] == "not_found" for c in report["candidates"][1:])


def test_photos_to_try_are_stamped(sample):
    out, _ = sample
    for name in TRY:
        img = cv2.imread(str(out / "try" / f"{name}.jpg"))
        corner = img[-12:-4, 2:8]                                           # inside the white strip
        assert corner.mean() > 235, name


def test_different_photos_do_not_match_strongly(sample):
    _, archive = sample
    for r in credits():
        report = match(archive, load_image(PHOTOS / r["file"]))
        wrong = [c["meta"]["file"] for c in report["candidates"]
                 if c["label"] == "strong" and c["meta"]["file"] != r["file"]]
        assert not wrong, (r["file"], wrong)


def test_rebuilds_its_own_folder_but_never_another(tmp_path):
    mine = tmp_path / "notes.txt"
    mine.write_text("keep me")
    with pytest.raises(SystemExit, match="nothing was changed"):
        main(["build", "--out", str(tmp_path)])
    assert mine.read_text() == "keep me" and [p.name for p in tmp_path.iterdir()] == ["notes.txt"]
    out = tmp_path / "demo"
    out.mkdir()
    (out / MARKER).write_text("")
    (out / "half-built").write_text("")
    assert not is_built(out)
    main(["build", "--out", str(out)])
    assert is_built(out) and not (out / "half-built").exists()


def test_report_links_to_the_photo_page_not_a_fact_check(sample):
    out, archive = sample
    t = translator("en")
    view = views.report_view("r1", match(archive, load_image(out / "try" / "cropped.jpg")), "demo", "demo", t)
    assert t(view["shown"]["source_link"]) == "Open the photo's page"
    assert views._source_link("https://dubawa.org/x") == "open_source"
