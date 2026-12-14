import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from app.db.models import ActionStatus, InsightsStatus, MeetingStatus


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
    meeting_date: date | None
    insights_status: InsightsStatus
    insights_error: str | None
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


class ActionItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    idx: int
    task: str
    owner_speaker_id: uuid.UUID | None
    owner_name: str | None
    owner: str | None = None  # resolved display name for convenience
    deadline_text: str | None
    deadline_date: date | None
    priority: str
    status: ActionStatus
    segment_idx: int | None


class ActionItemUpdate(BaseModel):
    task: str | None = None
    status: ActionStatus | None = None
    owner_speaker_id: uuid.UUID | None = None
    owner_name: str | None = None
    deadline_date: date | None = None
    clear_deadline: bool = False
    clear_owner: bool = False


class InsightsOut(BaseModel):
    status: InsightsStatus
    error: str | None
    model: str | None
    created_at: datetime | None
    data: dict | None
    action_items: list[ActionItemOut]
