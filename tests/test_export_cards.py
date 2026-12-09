import csv
import json

import pytest

from scripts.export_cards import COLUMNS, build_cards, main
from tests.conftest import ROOT

DEV_CSV = ROOT / "data" / "cards" / "dev_cards.csv"
SKELETON_CSV = ROOT / "data" / "cards" / "cards.csv"


def row(**kw):
    base = {c: "" for c in COLUMNS}
    base.update(
        card_id="C-901", topic="pvc", lang="en", question="Q?", answer="An answer.",
        source_title="Title", source_section="s.1", status="live", checked_on="2026-12-02",
    )
    base.update(kw)
    return base


def system_rows():
    return [
        row(card_id="C-000", topic="system", question="", answer="Can't confirm.", source_title="", source_section=""),
        row(card_id="C-001", topic="system", question="Who?", answer="Only how voting works.", source_title="", source_section=""),
    ]


def errors_for(*rows, include_drafts=False):
    return build_cards(list(rows), include_drafts)[1]["errors"]


def read_rows(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def test_clean_export_of_dev_cards():
    cards, report = build_cards(read_rows(DEV_CSV), include_drafts=True)
    assert report["errors"] == []
    assert [c["card_id"] for c in cards] == ["C-000", "C-001", "C-901", "C-902", "C-903", "C-904"]
    kinds = {c["card_id"]: c["kind"] for c in cards}
    assert kinds["C-000"] == "cant_confirm" and kinds["C-001"] == "not_our_area" and kinds["C-901"] == "answer"
    c901 = cards[2]
    assert c901["faq_id"] == "FAQ-005"
    assert c901["source"] == {"title": "TEST SOURCE (dev only)", "url": "", "section": "n/a"}
    en = c901["langs"]["en"]
    assert en["status"] == "live" and en["reviewer"] is None
    assert len(en["paraphrases"]) == 3
    assert en["audio"] == "audio/C-901.en.ogg"
    assert c901["langs"]["pcm"]["reviewer"] == "DEV ONLY"
    for card in cards[2:]:
        for entry in card["langs"].values():
            assert entry["answer"] == "TEST ANSWER for development only. Not real election information."


def test_skeleton_exports_nothing_but_is_valid():
    cards, report = build_cards(read_rows(SKELETON_CSV), include_drafts=False)
    assert cards == [] and report["errors"] == []
    assert len(read_rows(SKELETON_CSV)) == 44


def test_bad_id_lang_status():
    errs = errors_for(row(card_id="C-91"), row(card_id="C-902", lang="fr"), row(card_id="C-903", status="done"))
    assert any("card_id" in e for e in errs)
    assert any("lang 'fr'" in e for e in errs)
    assert any("status 'done'" in e for e in errs)


def test_blank_status_means_draft():
    cards, report = build_cards([row(status="")])
    assert cards == [] and report["skipped"]


def test_repeated_pair():
    errs = errors_for(row(), row())
    assert errs and "row 3 (C-901/en)" in errs[0] and "more than once" in errs[0]


def test_kind_from_id():
    cards, _ = build_cards(system_rows() + [row()])
    assert [c["kind"] for c in cards] == ["cant_confirm", "not_our_area", "answer"]


def test_drafts_skipped_or_warned():
    cards, report = build_cards([row(status="draft")])
    assert cards == []
    cards, report = build_cards([row(status="draft")], include_drafts=True)
    assert len(cards) == 1 and cards[0]["langs"]["en"]["status"] == "draft"
    cards, report = build_cards([row(status="draft", answer="")], include_drafts=True)
    assert cards == [] and report["warnings"] and not report["errors"]


def test_non_draft_needs_answer():
    assert any("answer is empty" in e for e in errors_for(row(status="checked", answer="")))


def test_question_required_except_c000():
    assert any("question is required" in e for e in errors_for(row(question="")))
    assert errors_for(*system_rows()) == []


def test_topic_must_be_known():
    assert any("topic" in e for e in errors_for(row(topic="weather")))


def test_answer_cards_need_source():
    assert any("source_title" in e for e in errors_for(row(source_section="")))
    assert any("source_title" in e for e in errors_for(row(source_title="")))


def test_word_limits():
    assert any("limit is 60" in e for e in errors_for(row(answer="word " * 61)))
    cards, report = build_cards([row(answer="word " * 45)])
    assert len(cards) == 1 and any("45 words" in w for w in report["warnings"])


def test_checked_on_date():
    assert any("checked_on" in e for e in errors_for(row(checked_on="2026-13-01")))
    assert any("checked_on" in e for e in errors_for(row(checked_on="02/12/2026")))


def test_reviewer_needed_for_reviewed_non_english():
    assert any("reviewer" in e for e in errors_for(row(lang="pcm", status="live")))
    assert not errors_for(row(lang="pcm", status="live", reviewer="Ada"))
    assert not errors_for(row(lang="pcm", status="checked"))


def test_card_level_fields_must_match():
    errs = errors_for(row(), row(lang="pcm", reviewer="Ada", source_section="s.2"))
    assert any("source_section" in e and "differs" in e for e in errs)


def test_paraphrases_and_audio():
    cards, _ = build_cards([row(paraphrases=" one | | two |", audio_file="audio/custom.ogg")])
    entry = cards[0]["langs"]["en"]
    assert entry["paraphrases"] == ["one", "two"]
    assert entry["audio"] == "audio/custom.ogg"


def test_cli_writes_dev_json(tmp_path, capsys):
    out = tmp_path / "cards.json"
    assert main(["--in", str(DEV_CSV), "--out", str(out), "--include-drafts"]) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert len(data) == 6
    assert "en: 6 live" in capsys.readouterr().out


def test_cli_skeleton_warns(tmp_path, capsys):
    out = tmp_path / "cards.json"
    assert main(["--in", str(SKELETON_CSV), "--out", str(out)]) == 0
    text = capsys.readouterr().out
    assert "Exported 0 cards" in text and "C-000" in text and "C-001" in text


def test_cli_rejects_wrong_header(tmp_path, capsys):
    bad = tmp_path / "bad.csv"
    bad.write_text("card_id,lang,question\nC-901,en,Q?\n", encoding="utf-8")
    out = tmp_path / "cards.json"
    assert main(["--in", str(bad), "--out", str(out)]) == 1
    assert "Expected" in capsys.readouterr().out
    assert not out.exists()


def test_cli_errors_write_nothing(tmp_path, capsys):
    bad = tmp_path / "bad.csv"
    with open(bad, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader()
        w.writerow(row(answer=""))
    out = tmp_path / "cards.json"
    assert main(["--in", str(bad), "--out", str(out)]) == 1
    assert "row 2 (C-901/en)" in capsys.readouterr().out
    assert not out.exists()
