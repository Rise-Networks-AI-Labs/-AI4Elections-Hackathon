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


def test_mid_sentence_verdict_words_are_flagged_not_rewritten():
    t = "Rally video falsely shared as another crowd"
    assert strip_verdict(t) == t and has_verdict_word(t)
    assert not has_verdict_word("Video shows a rally in Jos")
