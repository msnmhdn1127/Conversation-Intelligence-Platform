from app.pipeline.align import assign_speakers, join_words
from app.pipeline.types import ASRSegment, SpeakerTurn, Word


def test_splits_segment_at_speaker_change():
    seg = ASRSegment(0, 3, "", [Word(0, 1, " hi"), Word(1, 2, " there"), Word(2, 3, " bye")])
    turns = [SpeakerTurn(0, 1.9, "A"), SpeakerTurn(1.9, 3, "B")]
    out = assign_speakers([seg], turns)
    assert [(s.speaker, s.text) for s in out] == [("A", "hi there"), ("B", "bye")]


def test_merges_across_asr_segments_for_same_speaker():
    segs = [
        ASRSegment(0, 1, "", [Word(0, 1, " one")]),
        ASRSegment(1.2, 2, "", [Word(1.2, 2, " two")]),
    ]
    out = assign_speakers(segs, [SpeakerTurn(0, 2, "A")])
    assert len(out) == 1 and out[0].text == "one two"


def test_long_pause_starts_new_segment():
    segs = [ASRSegment(0, 10, "", [Word(0, 1, " a"), Word(5, 6, " b")])]
    out = assign_speakers(segs, [SpeakerTurn(0, 10, "A")], max_gap_s=1.5)
    assert len(out) == 2


def test_word_outside_any_turn_goes_to_nearest_speaker():
    segs = [ASRSegment(0, 6, "", [Word(5.0, 5.5, " late")])]
    out = assign_speakers(segs, [SpeakerTurn(0, 2, "A"), SpeakerTurn(2, 4.8, "B")])
    assert out[0].speaker == "B"


def test_no_diarization_leaves_speaker_empty():
    out = assign_speakers([ASRSegment(0, 1, "", [Word(0, 1, " solo")])], [])
    assert out[0].speaker is None and out[0].text == "solo"


def test_join_words_handles_plain_and_whisper_tokens():
    assert join_words([Word(0, 1, "a"), Word(1, 2, "b")]) == "a b"
    assert join_words([Word(0, 1, " a"), Word(1, 2, "b")]) == "ab"
