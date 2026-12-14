import pytest

from aci_eval import text_metrics as tm
from aci_eval.ami import RefWord, parse_abstractive_xml, reference_segments
from aci_eval.cli import aggregate_insights, render_insights_report

ABSSUMM = b"""<?xml version="1.0" encoding="ISO-8859-1"?>
<nite:root nite:id="ES2002a.abssumm" xmlns:nite="http://nite.sourceforge.net/">
  <abstract nite:id="a"><sentence nite:id="s1">The project manager opened
  the meeting.</sentence><sentence nite:id="s2">The team discussed the remote.</sentence></abstract>
  <actions nite:id="b"><sentence nite:id="s3">The industrial designer will research materials.</sentence></actions>
  <decisions nite:id="c"><sentence nite:id="s4">The remote will be yellow.</sentence></decisions>
  <problems nite:id="d"/>
</nite:root>"""


def test_parse_abstractive_xml():
    out = parse_abstractive_xml(ABSSUMM)
    assert out["abstract"] == [
        "The project manager opened the meeting.",
        "The team discussed the remote.",
    ]
    assert out["actions"] == ["The industrial designer will research materials."]
    assert out["decisions"] == ["The remote will be yellow."]
    assert out["problems"] == []


def test_reference_segments_groups_turns():
    words = [
        RefWord(0.0, 0.3, "A", "hello"),
        RefWord(0.3, 0.6, "A", "all"),
        RefWord(0.7, 1.0, "B", "hi"),
        RefWord(5.0, 5.2, "B", "later"),
    ]
    segs = reference_segments(words)
    assert [(s["idx"], s["speaker"], s["text"]) for s in segs] == [
        (0, "SPEAKER_A", "hello all"),
        (1, "SPEAKER_B", "hi"),
        (2, "SPEAKER_B", "later"),
    ]


def test_rouge():
    assert tm.rouge_n("the cat sat", "the cat sat", 1) == pytest.approx(1.0)
    assert tm.rouge_n("the cat sat", "the cat", 2) == pytest.approx(2 * 1 * 0.5 / 1.5)
    assert tm.rouge_l("a b c d", "a c d") == pytest.approx(2 * 1 * 0.75 / 1.75)
    assert tm.rouge_l("", "x") == 0.0


def test_one_to_one_and_counts():
    pairs = [(0, 0), (0, 1), (1, 0), (1, 1), (5, 0)]
    assert tm.one_to_one(pairs, 2, 2) == [(0, 0), (1, 1)]
    c = tm.match_counts(["a", "b", "c"], ["x", "y"], [(0, 0), (2, 1)])
    assert (c.precision, c.recall) == (1.0, pytest.approx(2 / 3))
    assert c.f1 == pytest.approx(0.8)


def test_lexical_matches_pairs_similar_items():
    gold = ["The designer will research materials", "Marketing will survey users"]
    pred = ["Survey users about remotes (marketing)", "Research materials for the case"]
    assert sorted(tm.lexical_matches(gold, pred, threshold=0.3)) == [(0, 1), (1, 0)]


def test_aggregate_and_report():
    rows = [
        {
            "meeting": "m1",
            "latency_s": 10,
            "actions": tm.MatchCounts(2, 2, 1).as_dict(),
            "decisions": tm.MatchCounts(1, 0, 0).as_dict(),
            "rouge": {"rouge1": 0.4, "rouge2": 0.1, "rougeL": 0.3},
            "summary_judge": {"coverage": 4, "accuracy": 5, "conciseness": 3, "rationale": ""},
        },
        {
            "meeting": "m2",
            "latency_s": 20,
            "actions": tm.MatchCounts(2, 4, 2).as_dict(),
            "decisions": tm.MatchCounts(1, 1, 1).as_dict(),
            "rouge": {"rouge1": 0.6, "rouge2": 0.3, "rougeL": 0.5},
        },
    ]
    s = aggregate_insights(rows)
    assert s["actions"]["precision"] == pytest.approx(3 / 6)
    assert s["actions"]["recall"] == pytest.approx(3 / 4)
    assert s["decisions"]["f1"] == pytest.approx(2 * 1 * 0.5 / 1.5)
    assert s["rouge"]["rougeL"] == pytest.approx(0.4)
    assert s["summary_judge"]["coverage"] == 4
    report = render_insights_report(
        {
            "split": "test",
            "model": "claude-opus-5-5",
            "effort": "high",
            "matcher": "judge",
            "input": "x",
        },
        s,
        rows,
    )
    assert "| Action items | 50.0% | 75.0% | 60.0% |" in report
