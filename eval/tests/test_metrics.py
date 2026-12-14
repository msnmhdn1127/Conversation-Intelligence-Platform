import pytest

from aci_eval import metrics
from aci_eval.ami import parse_words_xml
from aci_eval.cli import aggregate

WORDS_XML = b"""<?xml version="1.0" encoding="ISO-8859-1"?>
<nite:root nite:id="ES2004a.A.words" xmlns:nite="http://nite.sourceforge.net/">
  <w nite:id="1" starttime="0.5" endtime="0.8">Okay</w>
  <w nite:id="2" starttime="0.8" endtime="0.9" punc="true">.</w>
  <vocalsound nite:id="3" starttime="1.0" endtime="1.2" type="laugh"/>
  <disfmarker nite:id="4" starttime="1.2" endtime="1.3"/>
  <w nite:id="5" starttime="1.3" endtime="1.6">let's</w>
  <w nite:id="6" starttime="1.6" endtime="1.9">start</w>
</nite:root>"""


def test_parse_words_xml_skips_punctuation_and_events():
    words = parse_words_xml(WORDS_XML, "A")
    assert [w.text for w in words] == ["Okay", "let's", "start"]
    assert words[0].start == 0.5 and words[0].speaker == "A"


def test_normalize_text():
    assert metrics.normalize_text("Um, OKAY -- let's start. Uh-huh!") == "okay let's start"


def test_wer_and_cer():
    r = metrics.wer("the cat sat on the mat", "the cat sat on mat")
    assert r["wer"] == pytest.approx(1 / 6) and r["deletions"] == 1
    assert metrics.wer("Hello, world.", "hello world")["wer"] == 0
    assert metrics.cer("abcd", "abce") == pytest.approx(0.25)


def test_der_perfect_and_confused():
    ref = [(0, 10, "A"), (10, 20, "B")]
    assert metrics.der(ref, [(0, 10, "x"), (10, 20, "y")])["der"] == pytest.approx(0)
    # Labels are mapped optimally, so one cluster covering both speakers = 50% confusion.
    out = metrics.der(ref, [(0, 20, "x")])
    assert out["der"] == pytest.approx(0.5) and out["confusion"] == pytest.approx(0.5)


def test_der_respects_uem():
    ref = [(0, 10, "A"), (10, 20, "B")]
    out = metrics.der(ref, [(0, 10, "x")], uem=(0, 10))
    assert out["der"] == pytest.approx(0)


def test_rttm_round_trip(tmp_path):
    p = tmp_path / "m.rttm"
    metrics.write_rttm(p, "m", [(0.37, 1.76, "A")])
    assert metrics.read_rttm(p) == [(0.37, pytest.approx(1.76), "A")]


def test_aggregate_is_corpus_level():
    rows = [
        {
            "ref_words": 100,
            "substitutions": 10,
            "deletions": 0,
            "insertions": 0,
            "cer": 0.1,
            "audio_s": 60,
            "processing_s": 6,
            "der": 0.2,
            "total_s": 50,
        },
        {
            "ref_words": 300,
            "substitutions": 0,
            "deletions": 10,
            "insertions": 0,
            "cer": 0.0,
            "audio_s": 120,
            "processing_s": 12,
            "der": 0.1,
            "total_s": 150,
        },
    ]
    s = aggregate(rows)
    assert s["wer"] == pytest.approx(20 / 400)
    assert s["rtf"] == pytest.approx(0.1)
    assert s["der"] == pytest.approx((0.2 * 50 + 0.1 * 150) / 200)
