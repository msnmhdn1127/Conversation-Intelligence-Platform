"""Generate, store and normalise meeting insights."""

import logging
import uuid
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import (
    ActionItem,
    Insights,
    InsightsStatus,
    Meeting,
    MeetingStatus,
    Segment,
    Speaker,
)
from app.llm.client import InsightsError, InsightsExtractor
from app.llm.schemas import MeetingInsights

log = logging.getLogger(__name__)


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _clamp_segment(idx: int | None, n: int) -> int | None:
    if idx is None or n == 0:
        return None
    return idx if 0 <= idx < n else None


async def generate_insights(
    session: AsyncSession, meeting_id: uuid.UUID, extractor: InsightsExtractor
) -> Insights | None:
    meeting = await session.get(Meeting, meeting_id)
    if meeting is None:
        raise ValueError(f"meeting {meeting_id} not found")
    if meeting.status != MeetingStatus.completed:
        raise InsightsError("transcript is not ready yet")

    speakers = list(
        (await session.execute(select(Speaker).where(Speaker.meeting_id == meeting_id))).scalars()
    )
    by_id = {s.id: s for s in speakers}
    by_label = {s.label: s for s in speakers}
    segs = list(
        (
            await session.execute(
                select(Segment).where(Segment.meeting_id == meeting_id).order_by(Segment.idx)
            )
        ).scalars()
    )
    rows = [
        {
            "idx": s.idx,
            "start": s.start,
            "speaker": by_id[s.speaker_id].label if s.speaker_id in by_id else None,
            "text": s.text,
        }
        for s in segs
    ]
    names = {s.label: s.display_name for s in speakers if s.display_name}

    meeting.insights_status = InsightsStatus.processing
    meeting.insights_error = None
    await session.commit()

    try:
        result = await extractor.extract(
            rows, meeting.meeting_date or meeting.created_at.date(), meeting.title, names
        )
    except Exception as exc:  # noqa: BLE001 - record any failure on the meeting
        log.exception("insights failed for %s", meeting_id)
        meeting.insights_status = InsightsStatus.failed
        meeting.insights_error = str(exc)[:2000]
        await session.commit()
        return None

    ins = sanitize(result.insights, set(by_label), len(segs))
    await session.execute(delete(ActionItem).where(ActionItem.meeting_id == meeting_id))
    existing = await session.get(Insights, meeting_id)
    if existing is not None:
        await session.delete(existing)
        await session.flush()
    record = Insights(
        meeting_id=meeting_id,
        model=result.model,
        data=ins.model_dump(mode="json"),
        usage=result.usage,
    )
    session.add(record)
    for i, item in enumerate(ins.action_items):
        owner = by_label.get(item.owner_speaker) if item.owner_speaker else None
        session.add(
            ActionItem(
                meeting_id=meeting_id,
                idx=i,
                task=item.task,
                owner_speaker_id=owner.id if owner else None,
                owner_name=item.owner_name,
                deadline_text=item.deadline_text,
                deadline_date=_parse_date(item.deadline_date),
                priority=item.priority,
                segment_idx=item.segment,
            )
        )
    meeting.insights_status = InsightsStatus.completed
    await session.commit()
    return record


def sanitize(ins: MeetingInsights, labels: set[str], n_segments: int) -> MeetingInsights:
    """Drop references the model could not have meant (unknown speakers, out-of-range segments)."""
    ins = ins.model_copy(deep=True)
    for t in ins.topics:
        t.start_segment = _clamp_segment(t.start_segment, n_segments) or 0
    for d in ins.decisions:
        d.decided_by = [s for s in d.decided_by if s in labels]
        d.segment = _clamp_segment(d.segment, n_segments) or 0
    for a in ins.action_items:
        if a.owner_speaker not in labels:
            a.owner_speaker = None
        if _parse_date(a.deadline_date) is None:
            a.deadline_date = None
        a.segment = _clamp_segment(a.segment, n_segments) or 0
    ins.speaker_sentiment = [s for s in ins.speaker_sentiment if s.speaker in labels]
    ins.speaker_names = [s for s in ins.speaker_names if s.speaker in labels]
    ins.overall_sentiment_score = max(-1.0, min(1.0, ins.overall_sentiment_score))
    for s in ins.speaker_sentiment:
        s.score = max(-1.0, min(1.0, s.score))
    return ins


async def load_meeting_record(session: AsyncSession, meeting_id: uuid.UUID) -> Meeting | None:
    """Meeting with speakers, segments, insights and action items loaded (for exports)."""
    return (
        await session.execute(
            select(Meeting)
            .where(Meeting.id == meeting_id)
            .options(
                selectinload(Meeting.speakers),
                selectinload(Meeting.segments),
                selectinload(Meeting.insights),
                selectinload(Meeting.action_items).selectinload(ActionItem.owner_speaker),
            )
        )
    ).scalar_one_or_none()
