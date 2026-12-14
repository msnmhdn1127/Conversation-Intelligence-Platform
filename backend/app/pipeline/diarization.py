"""Speaker diarization with pyannote.audio."""

from pathlib import Path
from typing import Protocol

from app.pipeline.types import SpeakerTurn


class Diarizer(Protocol):
    def diarize(self, audio_path: Path, num_speakers: int | None = None) -> list[SpeakerTurn]: ...


class PyannoteDiarizer:
    def __init__(self, model: str, token: str | None, device: str = "auto") -> None:
        import torch
        from pyannote.audio import Pipeline

        pipeline = Pipeline.from_pretrained(model, token=token)
        if pipeline is None:
            raise RuntimeError(
                f"Could not load {model}. Accept its terms on Hugging Face and set ACI_HF_TOKEN."
            )
        if device == "cuda" or (device == "auto" and torch.cuda.is_available()):
            pipeline.to(torch.device("cuda"))
        self.pipeline = pipeline

    def diarize(self, audio_path: Path, num_speakers: int | None = None) -> list[SpeakerTurn]:
        kwargs = {"num_speakers": num_speakers} if num_speakers else {}
        output = self.pipeline(str(audio_path), **kwargs)
        # pyannote 4.x returns DiarizeOutput; its exclusive diarization has no overlaps,
        # which is what word-level alignment needs. 3.x returns an Annotation directly.
        annotation = getattr(output, "exclusive_speaker_diarization", None) or getattr(
            output, "speaker_diarization", output
        )
        return [
            SpeakerTurn(start=turn.start, end=turn.end, speaker=str(label))
            for turn, _, label in annotation.itertracks(yield_label=True)
        ]
