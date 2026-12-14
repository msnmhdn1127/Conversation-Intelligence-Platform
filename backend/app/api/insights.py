import uuid
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import ActionItem, Insights, InsightsStatus, Meeting, MeetingStatus, Speaker
from app.db.session import get_session
from app.export.docx_export import to_docx
from app.export.minutes import build_minutes, to_markdown
from app.export.pdf_export import to_pdf
from app.jobs import enqueue_insights
from app.llm.service import load_meeting_record
from app.schemas import ActionItemOut, ActionItemUpdate, InsightsOut

router = APIRouter(prefix="/api/meetings/{meeting_id}", tags=["insights"])


async def _meeting(session: AsyncSession, meeting_id: uuid.UUID) -> Meeting:
    meeting = await session.get(Meeting, meeting_id)
    if meeting is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "meeting not found")
    return meeting


def _action_out(a: ActionItem) -> ActionItemOut:
    out = ActionItemOut.model_validate(a)
    if a.owner_speaker is not None:
        out.owner = a.owner_speaker.display_name or a.owner_speaker.label
    else:
        out.owner = a.owner_name
    return out


async def _actions(session: AsyncSession, meeting_id: uuid.UUID) -> list[ActionItem]:
    return list(
        (
            await session.execute(
                select(ActionItem)
                .where(ActionItem.meeting_id == meeting_id)
                .options(selectinload(ActionItem.owner_speaker))
                .order_by(ActionItem.idx)
            )
        ).scalars()
    )


@router.get("/insights", response_model=InsightsOut)
async def get_insights(
    meeting_id: uuid.UUID, session: AsyncSession = Depends(get_session)
) -> InsightsOut:
    meeting = await _meeting(session, meeting_id)
    record = await session.get(Insights, meeting_id)
    return InsightsOut(
        status=meeting.insights_status,
        error=meeting.insights_error,
        model=record.model if record else None,
        created_at=record.created_at if record else None,
        data=record.data if record else None,
        action_items=[_action_out(a) for a in await _actions(session, meeting_id)],
    )


@router.post("/insights", response_model=InsightsOut, status_code=status.HTTP_202_ACCEPTED)
async def regenerate_insights(
    meeting_id: uuid.UUID,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
) -> InsightsOut:
    meeting = await _meeting(session, meeting_id)
    if meeting.status != MeetingStatus.completed:
        raise HTTPException(status.HTTP_409_CONFLICT, "transcript is not ready yet")
    if meeting.insights_status == InsightsStatus.processing:
        raise HTTPException(status.HTTP_409_CONFLICT, "insights are already being generated")
    meeting.insights_status = InsightsStatus.pending
    meeting.insights_error = None
    await session.commit()
    await enqueue_insights(meeting_id, background)
    return InsightsOut(
        status=InsightsStatus.pending,
        error=None,
        model=None,
        created_at=None,
        data=None,
        action_items=[],
    )


@router.patch("/action-items/{item_id}", response_model=ActionItemOut)
async def update_action_item(
    meeting_id: uuid.UUID,
    item_id: uuid.UUID,
    body: ActionItemUpdate,
    session: AsyncSession = Depends(get_session),
) -> ActionItemOut:
    item = await session.get(ActionItem, item_id)
    if item is None or item.meeting_id != meeting_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "action item not found")
    if body.task is not None and body.task.strip():
        item.task = body.task.strip()
    if body.status is not None:
        item.status = body.status
    if body.clear_owner:
        item.owner_speaker_id, item.owner_name = None, None
    if body.owner_speaker_id is not None:
        speaker = await session.get(Speaker, body.owner_speaker_id)
        if speaker is None or speaker.meeting_id != meeting_id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "unknown speaker")
        item.owner_speaker_id = speaker.id
    if body.owner_name is not None:
        item.owner_name = body.owner_name.strip() or None
    if body.clear_deadline:
        item.deadline_date, item.deadline_text = None, None
    if body.deadline_date is not None:
        item.deadline_date = body.deadline_date
    await session.commit()
    await session.refresh(item, ["owner_speaker"])
    return _action_out(item)


MEDIA = {
    "md": ("text/markdown; charset=utf-8", "md"),
    "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"),
    "pdf": ("application/pdf", "pdf"),
}


@router.get("/minutes")
async def export_minutes(
    meeting_id: uuid.UUID,
    format: Literal["md", "docx", "pdf"] = Query("pdf"),
    transcript: bool = Query(False, description="append the full transcript"),
    session: AsyncSession = Depends(get_session),
) -> Response:
    meeting = await load_meeting_record(session, meeting_id)
    if meeting is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "meeting not found")
    if meeting.status != MeetingStatus.completed:
        raise HTTPException(status.HTTP_409_CONFLICT, "transcript is not ready yet")
    minutes = build_minutes(meeting, include_transcript=transcript)
    if format == "md":
        content = to_markdown(minutes).encode()
    elif format == "docx":
        content = to_docx(minutes)
    else:
        content = to_pdf(minutes)
    media_type, ext = MEDIA[format]
    keep = (c if (c.isascii() and c.isalnum()) or c in "-_ " else "_" for c in meeting.title)
    safe = "".join(keep).strip() or "minutes"
    return Response(
        content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{safe} minutes.{ext}"'},
    )
