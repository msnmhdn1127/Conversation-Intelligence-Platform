import os
import subprocess
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import get_settings
from app.db.models import Base
from app.db.session import set_sessionmaker
from app.jobs import set_pipeline
from app.llm.client import InsightsResult
from app.llm.schemas import MeetingInsights
from app.main import create_app
from app.pipeline.runner import Pipeline
from app.pipeline.types import ASRSegment, SpeakerTurn, TranscriptionResult, Word


class FakeTranscriber:
    """Two speakers taking turns; words carry Whisper-style leading spaces."""

    def transcribe(self, audio_path: Path, language: str | None = None) -> TranscriptionResult:
        words1 = [Word(0.0, 0.4, " Let's"), Word(0.4, 0.8, " start"), Word(0.9, 1.4, " now.")]
        words2 = [Word(1.6, 2.0, " Sounds"), Word(2.0, 2.5, " good.")]
        return TranscriptionResult(
            language=language or "en",
            language_probability=0.99,
            duration_s=3.0,
            segments=[
                ASRSegment(0.0, 2.5, "Let's start now. Sounds good.", words1 + words2),
            ],
        )


class FakeDiarizer:
    def diarize(self, audio_path: Path, num_speakers: int | None = None) -> list[SpeakerTurn]:
        return [SpeakerTurn(0.0, 1.5, "SPEAKER_00"), SpeakerTurn(1.5, 3.0, "SPEAKER_01")]


SAMPLE_INSIGHTS = {
    "title": "Kickoff",
    "summary": "The team agreed to start now.",
    "key_points": ["Start immediately"],
    "topics": [{"title": "Start", "summary": "Agreed to start.", "start_segment": 0}],
    "decisions": [{"text": "Start the project now.", "decided_by": ["SPEAKER_00"], "segment": 0}],
    "action_items": [
        {
            "task": "Send the agenda",
            "owner_speaker": "SPEAKER_01",
            "owner_name": None,
            "deadline_text": "by Friday",
            "deadline_date": "2026-12-18",
            "priority": "high",
            "segment": 1,
        },
        {
            "task": "Book a room",
            "owner_speaker": "SPEAKER_09",  # unknown label: must be dropped
            "owner_name": "Sam",
            "deadline_text": None,
            "deadline_date": "soon",  # not a date: must be dropped
            "priority": "low",
            "segment": 99,  # out of range
        },
    ],
    "open_questions": ["Who else should join?"],
    "overall_sentiment": "positive",
    "overall_sentiment_score": 1.7,
    "speaker_sentiment": [
        {"speaker": "SPEAKER_00", "sentiment": "positive", "score": 0.6, "note": "eager"},
    ],
    "speaker_names": [{"speaker": "SPEAKER_01", "name": "Dana", "evidence": "seg 1"}],
}


class FakeExtractor:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.calls: list[dict] = []

    async def extract(self, segments, meeting_date, title=None, speaker_names=None):
        self.calls.append(
            {"segments": segments, "date": meeting_date, "title": title, "names": speaker_names}
        )
        if self.fail:
            raise RuntimeError("Claude credentials missing or invalid: set ANTHROPIC_API_KEY")
        return InsightsResult(
            insights=MeetingInsights.model_validate(SAMPLE_INSIGHTS),
            model="claude-opus-5-5",
            usage={"input_tokens": 100, "output_tokens": 50},
        )


@pytest.fixture
def extractor() -> FakeExtractor:
    return FakeExtractor()


@pytest.fixture
def sample_wav(tmp_path: Path) -> Path:
    path = tmp_path / "tone.wav"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=3",
            str(path),
        ],
        check=True,
    )
    return path


@pytest.fixture
async def client(tmp_path: Path, monkeypatch, extractor):
    monkeypatch.setenv("ACI_MEDIA_DIR", str(tmp_path / "media"))
    monkeypatch.setenv("ACI_QUEUE_BACKEND", "inline")
    get_settings.cache_clear()

    # ACI_TEST_DATABASE_URL points tests at a real Postgres (CI does this); default is SQLite.
    url = os.environ.get("ACI_TEST_DATABASE_URL") or f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"
    engine = create_async_engine(url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    set_sessionmaker(async_sessionmaker(engine, expire_on_commit=False))
    set_pipeline(
        Pipeline(transcriber=FakeTranscriber(), diarizer=FakeDiarizer(), insights=extractor)
    )

    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    await engine.dispose()
    get_settings.cache_clear()
