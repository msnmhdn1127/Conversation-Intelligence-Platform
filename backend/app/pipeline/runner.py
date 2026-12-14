"""Run the offline pipeline for one meeting and persist the speaker-attributed transcript."""

import logging
import time
import uuid
from functools import lru_cache
from pathlib import Path

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db.models import InsightsStatus, Meeting, MeetingStatus, Segment, Speaker
from app.llm.client import InsightsExtractor
from app.pipeline import audio
from app.pipeline.align import assign_speakers
from app.pipeline.asr import FasterWhisperTranscriber, Transcriber
from app.pipeline.diarization import Diarizer, PyannoteDiarizer
from app.pipeline.types import SpeakerSegment

log = logging.getLogger(__name__)


@lru_cache
def default_transcriber() -> Transcriber:
    s = get_settings()
    return FasterWhisperTranscriber(
        s.whisper_model, s.whisper_device, s.whisper_compute_type, s.whisper_beam_size
    )


@lru_cache
def default_insights() -> InsightsExtractor:
    from app.llm.client import ClaudeInsightsExtractor

    return ClaudeInsightsExtractor()


@lru_cache
def default_diarizer() -> Diarizer | None:
    s = get_settings()
    if not s.diarization_enabled:
        return None
    return PyannoteDiarizer(s.diarization_model, s.hf_token, s.whisper_device)


class Pipeline:
    def __init__(
        self,
        transcriber: Transcriber | None = None,
        diarizer: Diarizer | None = None,
        settings: Settings | None = None,
        use_default_diarizer: bool = True,
        insights: InsightsExtractor | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._insights = insights
        self._transcriber = transcriber
        self._diarizer = diarizer
        self._use_default_diarizer = use_default_diarizer

    @property
    def transcriber(self) -> Transcriber:
        return self._transcriber or default_transcriber()

    @property
    def insights(self) -> InsightsExtractor | None:
        if self._insights is not None:
            return self._insights
        return default_insights() if self.settings.insights_enabled else None

    @property
    def diarizer(self) -> Diarizer | None:
        if self._diarizer is not None:
            return self._diarizer
        return default_diarizer() if self._use_default_diarizer else None

    def run_file(
        self,
        media_path: Path,
        work_dir: Path,
        language: str | None = None,
        num_speakers: int | None = None,
    ) -> tuple[list[SpeakerSegment], dict]:
        """Pure file-to-transcript run; returns segments and run metadata (used by eval too)."""
        timings: dict[str, float] = {}
        t0 = time.perf_counter()
        wav = audio.normalize_audio(media_path, work_dir / "audio.wav")
        duration = audio.probe_duration(wav)
        timings["audio"] = time.perf_counter() - t0

        t0 = time.perf_counter()
        asr = self.transcriber.transcribe(wav, language=language)
        timings["asr"] = time.perf_counter() - t0

        turns = []
        if self.diarizer is not None:
            t0 = time.perf_counter()
            turns = self.diarizer.diarize(wav, num_speakers=num_speakers)
            timings["diarization"] = time.perf_counter() - t0

        t0 = time.perf_counter()
        segments = assign_speakers(asr.segments, turns)
        timings["align"] = time.perf_counter() - t0

        total = sum(timings.values())
        meta = {
            "audio_path": str(wav),
            "duration_s": duration,
            "language": asr.language,
            "language_probability": asr.language_probability,
            "timings": {k: round(v, 3) for k, v in timings.items()}
            | {"total": round(total, 3), "rtf": round(total / duration, 4) if duration else None},
            "turns": turns,
        }
        return segments, meta

    async def process_meeting(self, session: AsyncSession, meeting_id: uuid.UUID) -> None:
        meeting = await session.get(Meeting, meeting_id)
        if meeting is None:
            raise ValueError(f"meeting {meeting_id} not found")
        meeting.status = MeetingStatus.processing
        meeting.error = None
        await session.commit()

        try:
            work_dir = Path(meeting.media_path).parent
            segments, meta = self.run_file(Path(meeting.media_path), work_dir)
        except Exception as exc:  # noqa: BLE001 - any stage failure marks the meeting failed
            log.exception("pipeline failed for %s", meeting_id)
            meeting.status = MeetingStatus.failed
            meeting.error = str(exc)[:2000]
            await session.commit()
            return

        await session.execute(delete(Segment).where(Segment.meeting_id == meeting.id))
        await session.execute(delete(Speaker).where(Speaker.meeting_id == meeting.id))

        labels = sorted({s.speaker for s in segments if s.speaker})
        speakers = {lbl: Speaker(meeting_id=meeting.id, label=lbl) for lbl in labels}
        session.add_all(speakers.values())
        await session.flush()

        for i, s in enumerate(segments):
            session.add(
                Segment(
                    meeting_id=meeting.id,
                    speaker_id=speakers[s.speaker].id if s.speaker else None,
                    idx=i,
                    start=s.start,
                    end=s.end,
                    text=s.text,
                    words=[
                        {"start": w.start, "end": w.end, "text": w.text, "p": w.probability}
                        for w in s.words
                    ],
                )
            )
        meeting.audio_path = meta["audio_path"]
        meeting.duration_s = meta["duration_s"]
        meeting.language = meta["language"]
        meeting.timings = meta["timings"]
        meeting.status = MeetingStatus.completed
        await session.commit()

        try:
            extractor = self.insights
        except Exception as exc:  # noqa: BLE001 - e.g. SDK could not be configured
            meeting.insights_status = InsightsStatus.failed
            meeting.insights_error = str(exc)[:2000]
            await session.commit()
            return
        if extractor is None:
            meeting.insights_status = InsightsStatus.skipped
            await session.commit()
            return
        from app.llm.service import generate_insights

        await generate_insights(session, meeting.id, extractor)
