"""Attribute ASR words to diarization speakers and regroup into speaker segments."""

from bisect import bisect_right

from app.pipeline.types import ASRSegment, SpeakerSegment, SpeakerTurn, Word


def _overlap(a0: float, a1: float, b0: float, b1: float) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


def speaker_for_word(word: Word, turns: list[SpeakerTurn], starts: list[float]) -> str | None:
    """Speaker with the most overlap with the word; nearest turn if none overlaps."""
    if not turns:
        return None
    # Only turns that start before the word ends can overlap it.
    hi = bisect_right(starts, word.end)
    best, best_ov = None, 0.0
    for turn in turns[max(0, hi - 50) : hi]:
        ov = _overlap(word.start, word.end, turn.start, turn.end)
        if ov > best_ov:
            best, best_ov = turn.speaker, ov
    if best is not None:
        return best
    mid = (word.start + word.end) / 2
    nearest = min(turns, key=lambda t: min(abs(mid - t.start), abs(mid - t.end)))
    return nearest.speaker


def assign_speakers(
    asr_segments: list[ASRSegment],
    turns: list[SpeakerTurn],
    max_gap_s: float = 1.5,
) -> list[SpeakerSegment]:
    """Split ASR output at speaker changes (and long pauses) using word timestamps."""
    turns = sorted(turns, key=lambda t: t.start)
    starts = [t.start for t in turns]
    out: list[SpeakerSegment] = []

    for seg in asr_segments:
        words = seg.words or [Word(start=seg.start, end=seg.end, text=seg.text)]
        for word in words:
            spk = speaker_for_word(word, turns, starts)
            cur = out[-1] if out else None
            if cur and cur.speaker == spk and word.start - cur.end <= max_gap_s:
                cur.words.append(word)
                cur.end = max(cur.end, word.end)
            else:
                out.append(
                    SpeakerSegment(
                        start=word.start, end=word.end, speaker=spk, text="", words=[word]
                    )
                )
    for s in out:
        s.text = join_words(s.words)
    return out


def join_words(words: list[Word]) -> str:
    """Whisper words carry their own leading space (and none in CJK); plain tokens do not."""
    if any(w.text[:1].isspace() for w in words):
        return "".join(w.text for w in words).strip()
    return " ".join(w.text.strip() for w in words)
