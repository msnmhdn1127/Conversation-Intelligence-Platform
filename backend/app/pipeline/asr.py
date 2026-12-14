"""Speech-to-text with Faster-Whisper (multilingual, word timestamps)."""

from pathlib import Path
from typing import Protocol

from app.pipeline.types import ASRSegment, TranscriptionResult, Word


class Transcriber(Protocol):
    def transcribe(self, audio_path: Path, language: str | None = None) -> TranscriptionResult: ...


class FasterWhisperTranscriber:
    def __init__(
        self,
        model_size: str = "small",
        device: str = "auto",
        compute_type: str = "default",
        beam_size: int = 5,
    ) -> None:
        from faster_whisper import WhisperModel  # heavy import, kept lazy

        self.model = WhisperModel(model_size, device=device, compute_type=compute_type)
        self.beam_size = beam_size

    def transcribe(self, audio_path: Path, language: str | None = None) -> TranscriptionResult:
        segments_iter, info = self.model.transcribe(
            str(audio_path),
            language=language,  # None = auto-detect
            beam_size=self.beam_size,
            word_timestamps=True,
            vad_filter=True,
        )
        segments: list[ASRSegment] = []
        for seg in segments_iter:
            words = [
                Word(start=w.start, end=w.end, text=w.word, probability=w.probability)
                for w in (seg.words or [])
            ]
            segments.append(
                ASRSegment(start=seg.start, end=seg.end, text=seg.text.strip(), words=words)
            )
        return TranscriptionResult(
            language=info.language,
            language_probability=info.language_probability,
            duration_s=info.duration,
            segments=segments,
        )
