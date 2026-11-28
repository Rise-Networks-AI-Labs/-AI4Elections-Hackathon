"""Rule 1: outlet verdict labels are stripped from text that reaches a report."""
import pytest

from eri.wording import has_verdict_word, strip_verdict


@pytest.mark.parametrize("title, expected", [
    ("False! Adeleke has not withdrawn from the campaign", "Adeleke has not withdrawn from the campaign"),
    ("Misleading! Not all governors support the bid", "Not all governors support the bid"),
    ("FACT-CHECK: Did APC lose at the polling unit?", "Did APC lose at the polling unit?"),
    ("FACT CHECK: False! Test headline about Edo", "Test headline about Edo"),
    ("Did X threaten traders over votes? No, claim is false", "Did X threaten traders over votes?"),
    ("Footage of attack in Ondo, misleading", "Footage of attack in Ondo"),
    ("Image of campaign in Ekiti, AI-generated", "Image of campaign in Ekiti"),
    ("Links promising Osun election rewards is malicious", "Links promising Osun election rewards"),
    ("Don\u2019t be fooled: X never promised cheap petrol", "X never promised cheap petrol"),
    ("Claim that INEC moved the date, false.", "Claim that INEC moved the date"),
    ("Is this true?", "Is this true?"),                        # a question, not a label
    ("Hospital commissioned by the governor not empty", "Hospital commissioned by the governor not empty"),
])
def test_strip_verdict(title, expected):
    assert strip_verdict(title) == expected


@pytest.mark.parametrize("title, expected", [
    ("Rally video falsely shared as another crowd", "Rally video shared as another crowd"),
    ("X wrongly attributed to the governor", "X attributed to the governor"),
    ("Fake INEC letter on postponement circulates", "Purported INEC letter on postponement circulates"),
    ("Video of fake ballot papers in Kano", "Video of purported ballot papers in Kano"),
    ("Doctored image of candidate at rally", "Purported image of candidate at rally"),
    ("False claims about BVAS in Edo", "Claims about BVAS in Edo"),
    ("Fake news on Osun results trends", "Claims on Osun results trends"),
    ("FALSE: Photo falsely shared as Ekiti crowd", "Photo shared as Ekiti crowd"),
    ("Viral fake Osun tally circulates", "Viral purported Osun tally circulates"),
    ("Old false alarm about Lagos polls", "Old alarm about Lagos polls"),
])
def test_mid_sentence_rewrites_keep_the_claim(title, expected):
    out = strip_verdict(title)
    assert out == expected and not has_verdict_word(out)


def test_unsafe_mid_sentence_words_are_left_and_flagged():
    for t in ("Is this video of the governor authentic?", "Claim of fraud at Ward 4 collation centre",
              "Claim that the tally sheet is fake circulates"):
        assert strip_verdict(t) == t and has_verdict_word(t)
    assert not has_verdict_word("Video shows a rally in Jos")
