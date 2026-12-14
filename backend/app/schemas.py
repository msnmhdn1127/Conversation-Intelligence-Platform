import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.db.models import MeetingStatus


class MeetingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    original_filename: str
    status: MeetingStatus
    language: str | None
    duration_s: float | None
    timings: dict | None
    error: str | None
    created_at: datetime


class SpeakerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    label: str
    display_name: str | None


class SpeakerUpdate(BaseModel):
    display_name: str | None


class SegmentOut(BaseModel):
    id: uuid.UUID
    idx: int
    start: float
    end: float
    text: str
    speaker_id: uuid.UUID | None
    speaker: str | None


class TranscriptOut(BaseModel):
    meeting: MeetingOut
    speakers: list[SpeakerOut]
    segments: list[SegmentOut]
