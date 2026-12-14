"""Plain data types shared by pipeline stages. No ML imports here."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Word:
    start: float
    end: float
    text: str
    probability: float | None = None


@dataclass
class ASRSegment:
    start: float
    end: float
    text: str
    words: list[Word] = field(default_factory=list)


@dataclass
class TranscriptionResult:
    language: str | None
    language_probability: float | None
    duration_s: float
    segments: list[ASRSegment]


@dataclass(frozen=True)
class SpeakerTurn:
    start: float
    end: float
    speaker: str


@dataclass
class SpeakerSegment:
    """A run of consecutive words attributed to one speaker."""

    start: float
    end: float
    speaker: str | None
    text: str
    words: list[Word]
