"""Transcription, diarization and speed metrics."""

import re
import unicodedata
from collections.abc import Iterable

import jiwer

# Disfluencies and fillers that AMI transcribes inconsistently; removed from both sides.
FILLERS = {"um", "uh", "hmm", "mm", "mm-hmm", "uh-huh", "huh", "er", "erm", "ah", "eh", "oh"}


def normalize_text(text: str) -> str:
    """Lowercase, strip punctuation (keeping apostrophes in words), drop fillers."""
    text = unicodedata.normalize("NFKC", text).lower()
    text = re.sub(r"[^\w\s'-]", " ", text)
    text = re.sub(r"(?<!\w)['-]|['-](?!\w)", " ", text)
    return " ".join(t for t in text.split() if t not in FILLERS)


def wer(reference: str, hypothesis: str) -> dict:
    ref, hyp = normalize_text(reference), normalize_text(hypothesis)
    out = jiwer.process_words(ref, hyp)
    return {
        "wer": out.wer,
        "substitutions": out.substitutions,
        "deletions": out.deletions,
        "insertions": out.insertions,
        "ref_words": len(ref.split()),
    }


def cer(reference: str, hypothesis: str) -> float:
    return jiwer.cer(normalize_text(reference), normalize_text(hypothesis))


def der(
    reference: Iterable[tuple[float, float, str]],
    hypothesis: Iterable[tuple[float, float, str]],
    uem: tuple[float, float] | None = None,
    collar: float = 0.0,
    skip_overlap: bool = False,
) -> dict:
    """Diarization error rate with pyannote.metrics. Defaults: no collar, overlap scored."""
    from pyannote.core import Annotation, Segment, Timeline
    from pyannote.metrics.diarization import DiarizationErrorRate

    def to_ann(turns):
        ann = Annotation()
        for i, (s, e, spk) in enumerate(turns):
            ann[Segment(s, e), i] = spk
        return ann

    metric = DiarizationErrorRate(collar=collar, skip_overlap=skip_overlap)
    kwargs = {"uem": Timeline([Segment(*uem)])} if uem else {}
    detail = metric(to_ann(reference), to_ann(hypothesis), detailed=True, **kwargs)
    total = detail["total"] or 1.0
    return {
        "der": detail["diarization error rate"],
        "false_alarm": detail["false alarm"] / total,
        "missed": detail["missed detection"] / total,
        "confusion": detail["confusion"] / total,
        "total_s": detail["total"],
    }


def rtf(processing_s: float, audio_s: float) -> float:
    return processing_s / audio_s if audio_s else float("nan")


def read_rttm(path) -> list[tuple[float, float, str]]:
    turns = []
    for line in open(path):
        parts = line.split()
        if len(parts) >= 8 and parts[0] == "SPEAKER":
            start, dur = float(parts[3]), float(parts[4])
            turns.append((start, start + dur, parts[7]))
    return turns


def read_uem(path) -> tuple[float, float]:
    parts = open(path).read().split()
    return float(parts[2]), float(parts[3])


def write_rttm(path, meeting: str, turns: Iterable[tuple[float, float, str]]) -> None:
    with open(path, "w") as f:
        for s, e, spk in turns:
            f.write(f"SPEAKER {meeting} 1 {s:.3f} {e - s:.3f} <NA> <NA> {spk} <NA> <NA>\n")
