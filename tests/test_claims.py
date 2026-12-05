"""Caption and claim matching (build plan B1): report shape and wording, no organiser labels in any
output, abstention on unseen claims, the evaluation set and split, and the API. Offline: the embedding
model is replaced by a small deterministic fake (bag of hashed words), except in the last test, which
runs only when the real model has been downloaded."""
from __future__ import annotations

import csv
import hashlib
import importlib
import os
import re
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from eri.claims.known import KNOWN_CSV, KnownClaim, load_known
from eri.claims.match import MAX_CHARS, NOTE, ClaimMatcher, label_for, load_thresholds
from eri.wording import has_verdict_word
from eval import run_claims_eval as ev
from eval.claims import make_typos

ORGANISER_LABELS = re.compile(r"\b(true|false|misleading|unverifiable)\b", re.I)
THRESH = {"tuned": False, "main": {"weight": 0.5, "strong": 0.8, "possible": 0.5},
          "baseline": {"strong": 0.8, "possible": 0.5}}


class FakeEmbedder:
    """Hashed bag of words: same words -> same vector. Enough to test the plumbing, not quality."""
    name = "fake"

    def encode(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), 64))
        for i, t in enumerate(texts):
            for w in re.findall(r"[a-z]+", t.lower()):
                out[i, int(hashlib.md5(w.encode()).hexdigest(), 16) % 64] += 1
        return out / np.clip(np.linalg.norm(out, axis=1, keepdims=True), 1e-12, None)


@pytest.fixture(scope="module")
def main_matcher() -> ClaimMatcher:
    return ClaimMatcher(embedder=FakeEmbedder(), thresholds=THRESH)


@pytest.fixture(scope="module")
def base_matcher() -> ClaimMatcher:
    return ClaimMatcher(thresholds=THRESH)


# ---------- the known-claims index ----------
def test_known_claims_carry_no_organiser_label():
    with KNOWN_CSV.open(newline="") as f:
        header = next(csv.reader(f))
    assert header == ["claim_id", "family_id", "text", "fact_check_url"]
    known = load_known()
    assert len(known) == 207 and len({k.family_id for k in known}) == 16


def test_synthetic_claims_have_no_fact_check_link_and_reports_omit_it(base_matcher):
    assert all(k.fact_check_url == "" for k in load_known())
    assert all("fact_check_url" not in c for c in base_matcher.match("Voting has been moved")["candidates"])


def test_fact_check_url_is_shown_when_present(tmp_path):
    from eri.bot.bot import format_claim_report
    p = tmp_path / "k.csv"
    p.write_text("claim_id,family_id,text,fact_check_url\n"
                 "C1,F01,Ballot boxes arrived late.,https://example.org/fc/1\nC2,F02,Voting app works.,\n")
    known = load_known(p)
    assert known[0].fact_check_url == "https://example.org/fc/1" and known[1].fact_check_url == ""
    rep = ClaimMatcher(known, thresholds=THRESH).match("Ballot boxes arrived late.")
    assert rep["candidates"][0]["fact_check_url"] == "https://example.org/fc/1"
    assert "fact_check_url" not in rep["candidates"][1]
    assert "   Fact-check: https://example.org/fc/1" in format_claim_report(rep)


def test_old_file_without_the_column_still_loads(tmp_path):
    p = tmp_path / "k.csv"
    p.write_text("claim_id,family_id,text\nC1,F01,x\n")
    assert load_known(p)[0].fact_check_url == ""


def test_loading_a_file_with_labels_is_refused(tmp_path):
    p = tmp_path / "k.csv"
    p.write_text("claim_id,family_id,text,label\nC1,F01,x,false\n")
    with pytest.raises(ValueError):
        load_known(p)


# ---------- report shape and wording ----------
@pytest.mark.parametrize("fixture", ["main_matcher", "base_matcher"])
def test_report_has_the_rule_3_parts(request, fixture):
    m = request.getfixturevalue(fixture)
    rep = m.match("Voting has been moved to next week in Kano LGA-3, share to warn others.")
    assert rep["kind"] == "claim" and rep["note"] == NOTE
    assert rep["known_claims"] == 207 and rep["known_families"] == 16
    assert rep["known_claims_updated_at"] and rep["known_claims_source"]
    assert len(rep["candidates"]) == 5
    assert len({c["family_id"] for c in rep["candidates"]}) == 5            # one per family
    for c in rep["candidates"]:
        assert c["label"] in {"strong", "possible", "not_found"}
        assert {"family_id", "claim_id", "text", "meaning_similarity", "wording_similarity"} <= c.keys()
        assert "score" not in c                                                 # no combined number shown
    assert rep["label"] == "strong" and rep["candidates"][0]["family_id"] == "F06"
    assert rep["summary"].startswith("Closely resembles a known claim (F06)")


def test_baseline_report_says_meaning_is_not_measured(base_matcher):
    rep = base_matcher.match("Polling unit in Kano LGA-3 opened on schedule.")
    assert "wording similarity only" in rep["method"]
    assert all(c["meaning_similarity"] is None for c in rep["candidates"])


def test_main_report_shows_both_signals_separately(main_matcher):
    c = main_matcher.match("Turnout was low in Lagos LGA-3, this proves the whole process is rigged.")["candidates"][0]
    assert isinstance(c["meaning_similarity"], float) and isinstance(c["wording_similarity"], float)


@pytest.mark.parametrize("text", ["The weather in Ibadan is sunny today and the market is busy.", "", "   "])
def test_unrelated_or_empty_text_is_not_found_with_the_exact_wording(main_matcher, text):
    rep = main_matcher.match(text)
    assert rep["label"] == "not_found"
    assert rep["summary"] == ("No close match among 207 known claims. "
                              "This says nothing about whether the claim is new or accurate.")


def test_long_text_is_cut_to_the_limit(main_matcher):
    assert main_matcher.match("x" * (MAX_CHARS * 3))["label"] in {"strong", "possible", "not_found"}


def test_label_rule():
    assert label_for(0.9, 0.8, 0.5) == "strong"
    assert label_for(0.8, 0.8, 0.5) == "strong"
    assert label_for(0.6, 0.8, 0.5) == "possible"
    assert label_for(0.49, 0.8, 0.5) == "not_found"


def _all_texts() -> list[str]:
    variants, unseen = ev.load_set()
    return [r["text"] for r in variants + unseen]


def _strings(x) -> list[str]:
    """Every string in a report (keys and values); JSON booleans such as `false` are not words."""
    if isinstance(x, dict):
        return [s for k, v in x.items() for s in [k, *_strings(v)]]
    if isinstance(x, list):
        return [s for v in x for s in _strings(v)]
    return [x] if isinstance(x, str) else []


def test_no_organiser_label_or_verdict_word_in_any_output(main_matcher, base_matcher):
    from eri.bot.bot import format_claim_report

    for m in (main_matcher, base_matcher):
        for text in _all_texts():
            rep = m.match(text)
            out = " ".join(_strings(rep)) + format_claim_report(rep)
            assert not ORGANISER_LABELS.search(out), out
            assert not has_verdict_word(out), out


# ---------- thresholds and abstention ----------
def test_committed_thresholds_are_complete():
    t = load_thresholds()
    assert {"weight", "strong", "possible"} <= t["main"].keys() and {"strong", "possible"} <= t["baseline"].keys()
    for mode in ("main", "baseline"):
        assert 0 < t[mode]["possible"] <= t[mode]["strong"] <= 1


def test_baseline_with_committed_thresholds_never_says_strong_on_unseen_claims():
    m = ClaimMatcher()
    _, unseen = ev.load_set()
    labels = [m.match(u["text"])["label"] for u in unseen]
    assert "strong" not in labels
    assert labels.count("not_found") / len(labels) >= 0.8


def test_choose_thresholds_allows_no_false_strong_on_the_tuning_data():
    pos = [("F01", 0.9, "F01"), ("F02", 0.7, "F02"), ("F03", 0.6, "F04"), ("F05", 0.4, "F05")]
    t = ev.choose_thresholds(pos, neg=[0.3, 0.5])
    assert t["strong"] > 0.6 and t["possible"] <= t["strong"]
    wrong_or_unseen = [0.6, 0.3, 0.5]
    assert all(s < t["strong"] for s in wrong_or_unseen)


# ---------- the evaluation set ----------
def test_eval_set_shape_and_review_marks():
    variants, unseen = ev.load_set()
    fams = {v["family_id"] for v in variants}
    assert fams == {k.family_id for k in load_known()}
    for f in fams:
        rows = [v for v in variants if v["family_id"] == f]
        assert sum(r["language"] == "pcm" for r in rows) == 2
        assert sum(r["language"] == "mixed" for r in rows) == 1
        assert sum(r["kind"] == "typo" for r in rows) == 2
        assert sum(r["kind"] == "place_swap" for r in rows) == 1
    for r in variants + unseen:
        assert r["language"] in {"en", "pcm", "mixed"}
        if r["language"] in {"pcm", "mixed"}:
            assert r["review"] in {"draft, needs native-speaker review", "reviewed"}
    assert len(unseen) == 30 and {u["language"] for u in unseen} == {"en", "pcm"}


def test_place_swaps_use_places_not_in_the_known_claims():
    variants, _ = ev.load_set()
    known_text = " ".join(k.text for k in load_known())
    for v in variants:
        if v["kind"] == "place_swap":
            place = re.search(r"((?:[A-Z][a-z]+ )?[A-Z][a-z]+) LGA-\d", v["text"])
            assert place and f"{place.group(1)} LGA" not in known_text, v["text"]


def test_split_is_seeded_and_disjoint():
    variants, unseen = ev.load_set()
    a, b = ev.split(variants, unseen), ev.split(variants, unseen)
    assert a["tuning_families"] == b["tuning_families"]
    assert len(a["tuning_families"]) == len(a["test_families"]) == 8
    assert not set(a["tuning_families"]) & set(a["test_families"])
    tune_u = {u["unseen_id"] for u in a["tune"][1]}
    test_u = {u["unseen_id"] for u in a["test"][1]}
    assert len(tune_u) == len(test_u) == 15 and not tune_u & test_u


def test_typo_rules_are_seeded():
    import random
    text = "Please tell them the polling unit opened because everyone was there."
    assert make_typos.typo(text, random.Random(0)) == make_typos.typo(text, random.Random(0))
    assert "pls" in make_typos.typo(text, random.Random(0))


def test_evaluate_runs_on_the_test_split(main_matcher):
    variants, unseen = ev.load_set()
    sp = ev.split(variants, unseen)
    res = ev.evaluate(main_matcher, *sp["test"], "main")
    assert {"all", "language=en", "language=pcm", "language=mixed", "kind=typo"} <= res["slices"].keys()
    s = res["slices"]["all"]
    assert s["n"] == len(sp["test"][0]) and s["recall@1_ci"] and 0 <= s["f1"] <= 1
    assert res["unseen"]["all"]["n"] == 15


def test_tune_returns_a_weight_on_the_grid(main_matcher):
    variants, unseen = ev.load_set()
    sp = ev.split(variants, unseen)
    t = ev.tune(main_matcher, *sp["tune"], "main")
    assert t["weight"] in ev.WEIGHTS and t["possible"] <= t["strong"]


def test_custom_known_set_and_embedding_cache(tmp_path):
    known = [KnownClaim("C1", "F01", "Ballot boxes arrived late."), KnownClaim("C2", "F02", "Voting app works.")]
    m1 = ClaimMatcher(known, FakeEmbedder(), THRESH, cache_dir=tmp_path)
    assert len(list(tmp_path.glob("known_*.npy"))) == 1
    m2 = ClaimMatcher(known, FakeEmbedder(), THRESH, cache_dir=tmp_path)
    assert np.allclose(m1._emb, m2._emb)
    assert m1.match("Ballot boxes arrived late.")["candidates"][0]["family_id"] == "F01"


# ---------- API ----------
@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ERI_ARCHIVE", str(tmp_path / "archive"))
    monkeypatch.setenv("ERI_UPLOADS", str(tmp_path / "uploads"))
    monkeypatch.setenv("ERI_REVIEWER_KEYS", "tester:test-key")
    import eri.api.main as api
    api = importlib.reload(api)
    return TestClient(api.app), api


def test_claims_api_needs_a_key(client):
    c, _ = client
    assert c.post("/claims/match", json={"text": "x"}).status_code == 401
    assert c.post("/claims/match", json={"text": "x"}, headers={"X-API-Key": "nope"}).status_code == 401


def test_claims_api_report_is_stored_without_the_text(client, tmp_path):
    c, api = client
    text = "Anyone who posts a photo of their ballot gets a cash reward."
    r = c.post("/claims/match", json={"text": text}, headers={"X-API-Key": "test-key"})
    assert r.status_code == 200
    rep = r.json()
    assert rep["kind"] == "claim" and rep["label"] == "strong" and rep["note"] == NOTE
    assert rep["status"] == "unconfirmed" and rep["id"]
    # the text goes to uploads/<id>.txt (deleted after 24 h); the stored report does not repeat it
    assert (tmp_path / "uploads" / f"{rep['id']}.txt").read_text() == text
    who, stored = api.db.execute("SELECT reviewer, report FROM reports WHERE id=?", (rep["id"],)).fetchone()
    assert who == "tester"
    assert c.get(f"/reports/{rep['id']}", headers={"X-API-Key": "test-key"}).json()["label"] == "strong"
    assert '"query"' not in stored


def test_claims_api_rejects_empty_and_too_long_text(client):
    c, _ = client
    key = {"X-API-Key": "test-key"}
    assert c.post("/claims/match", json={"text": ""}, headers=key).status_code == 422
    assert c.post("/claims/match", json={"text": "   "}, headers=key).status_code == 422
    assert c.post("/claims/match", json={"text": "a" * (MAX_CHARS + 1)}, headers=key).status_code == 422


def test_claim_decision_needs_family_id_not_item_id(client):
    c, api = client
    key = {"X-API-Key": "test-key"}
    rid = c.post("/claims/match", json={"text": "Voting has been moved to next week."}, headers=key).json()["id"]
    r = c.post(f"/reports/{rid}/decision", headers=key, json={"item_id": 1, "decision": "confirm"})
    assert r.status_code == 400 and "family_id" in r.json()["detail"]
    assert not api.db.execute("SELECT * FROM audit_log").fetchall()
    r = c.post(f"/reports/{rid}/decision", headers=key, json={"family_id": "F06", "decision": "reject"})
    assert r.status_code == 200 and r.json()["added_item_id"] is None
    assert api.db.execute("SELECT reviewer, item_id, family_id, decision FROM audit_log").fetchall() == [
        ("tester", None, "F06", "reject")]


def test_retention_deletes_old_claim_texts(tmp_path):
    from eri.retention import purge
    p = tmp_path / "abc.txt"
    p.write_text("a claim")
    old = p.stat().st_mtime - 25 * 3600
    os.utime(p, (old, old))
    assert purge(tmp_path, 24) == ["abc.txt"]


# ---------- the real model (only when downloaded) ----------
REAL_MODEL = Path(os.environ.get("ERI_REAL_MODELS", "data/models"))


@pytest.mark.skipif(not (REAL_MODEL / "paraphrase-multilingual-MiniLM-L12-v2/onnx/model.onnx").is_file(),
                    reason="embedding model not downloaded (python -m eri.claims download)")
def test_real_model_ranks_a_pidgin_paraphrase_first():
    from eri.claims.embed import OnnxEmbedder
    emb = OnnxEmbedder(REAL_MODEL / "paraphrase-multilingual-MiniLM-L12-v2")
    v = emb.encode(["Voting has been moved to next week.", "Dem don shift voting go next week."])
    assert v.shape == (2, 384) and np.allclose(np.linalg.norm(v, axis=1), 1, atol=1e-5)
    m = ClaimMatcher(embedder=emb)
    rep = m.match("Dem don move voting for Kano LGA-1 go next week, share am make people know.")
    assert rep["candidates"][0]["family_id"] == "F06"
