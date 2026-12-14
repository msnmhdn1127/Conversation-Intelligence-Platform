import shutil
import uuid
from datetime import date
from pathlib import Path

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.db.models import InsightsStatus, Meeting, MeetingStatus, Segment, Speaker
from app.db.session import get_session
from app.jobs import enqueue_processing
from app.schemas import (
    MeetingOut,
    SegmentOut,
    SpeakerOut,
    SpeakerUpdate,
    TranscriptOut,
)

router = APIRouter(prefix="/api/meetings", tags=["meetings"])

AUDIO_EXT = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma", ".webm"}
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}
ALLOWED_EXT = AUDIO_EXT | VIDEO_EXT


async def _get_meeting(session: AsyncSession, meeting_id: uuid.UUID) -> Meeting:
    meeting = await session.get(Meeting, meeting_id)
    if meeting is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "meeting not found")
    return meeting


@router.post("", response_model=MeetingOut, status_code=status.HTTP_201_CREATED)
async def upload_meeting(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    title: str | None = Form(None),
    meeting_date: date | None = Form(None),
    session: AsyncSession = Depends(get_session),
) -> Meeting:
    settings = get_settings()
    filename = Path(file.filename or "upload").name
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            f"unsupported file type {ext or '(none)'}; allowed: {', '.join(sorted(ALLOWED_EXT))}",
        )

    meeting_id = uuid.uuid4()
    target_dir = settings.media_dir / str(meeting_id)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"original{ext}"
    limit = settings.max_upload_mb * 1024 * 1024
    written = 0
    with target.open("wb") as out:
        while chunk := await file.read(1024 * 1024):
            written += len(chunk)
            if written > limit:
                out.close()
                shutil.rmtree(target_dir, ignore_errors=True)
                raise HTTPException(
                    status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    f"file exceeds {settings.max_upload_mb} MB",
                )
            out.write(chunk)
    if written == 0:
        shutil.rmtree(target_dir, ignore_errors=True)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "empty file")

    meeting = Meeting(
        id=meeting_id,
        title=(title or Path(filename).stem)[:300],
        original_filename=filename,
        media_path=str(target),
        status=MeetingStatus.uploaded,
        meeting_date=meeting_date,
    )
    session.add(meeting)
    await session.commit()
    await enqueue_processing(meeting.id, background)
    return meeting


@router.get("", response_model=list[MeetingOut])
async def list_meetings(session: AsyncSession = Depends(get_session)) -> list[Meeting]:
    rows = await session.execute(select(Meeting).order_by(Meeting.created_at.desc()))
    return list(rows.scalars())


@router.get("/{meeting_id}", response_model=MeetingOut)
async def get_meeting(
    meeting_id: uuid.UUID, session: AsyncSession = Depends(get_session)
) -> Meeting:
    return await _get_meeting(session, meeting_id)


@router.get("/{meeting_id}/transcript", response_model=TranscriptOut)
async def get_transcript(
    meeting_id: uuid.UUID, session: AsyncSession = Depends(get_session)
) -> TranscriptOut:
    meeting = await _get_meeting(session, meeting_id)
    speakers = list(
        (
            await session.execute(
                select(Speaker).where(Speaker.meeting_id == meeting_id).order_by(Speaker.label)
            )
        ).scalars()
    )
    segs = (
        await session.execute(
            select(Segment)
            .where(Segment.meeting_id == meeting_id)
            .options(selectinload(Segment.speaker))
            .order_by(Segment.idx)
        )
    ).scalars()
    return TranscriptOut(
        meeting=MeetingOut.model_validate(meeting),
        speakers=[SpeakerOut.model_validate(s) for s in speakers],
        segments=[
            SegmentOut(
                id=s.id,
                idx=s.idx,
                start=s.start,
                end=s.end,
                text=s.text,
                speaker_id=s.speaker_id,
                speaker=(s.speaker.display_name or s.speaker.label) if s.speaker else None,
            )
            for s in segs
        ],
    )


@router.patch("/{meeting_id}/speakers/{speaker_id}", response_model=SpeakerOut)
async def rename_speaker(
    meeting_id: uuid.UUID,
    speaker_id: uuid.UUID,
    body: SpeakerUpdate,
    session: AsyncSession = Depends(get_session),
) -> Speaker:
    speaker = await session.get(Speaker, speaker_id)
    if speaker is None or speaker.meeting_id != meeting_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "speaker not found")
    speaker.display_name = (body.display_name or "").strip() or None
    await session.commit()
    return speaker


@router.post("/{meeting_id}/reprocess", response_model=MeetingOut)
async def reprocess(
    meeting_id: uuid.UUID,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
) -> Meeting:
    meeting = await _get_meeting(session, meeting_id)
    if meeting.status == MeetingStatus.processing:
        raise HTTPException(status.HTTP_409_CONFLICT, "meeting is already processing")
    meeting.status = MeetingStatus.uploaded
    meeting.insights_status = InsightsStatus.pending
    await session.commit()
    await enqueue_processing(meeting.id, background)
    return meeting


@router.get("/{meeting_id}/audio")
async def get_audio(
    meeting_id: uuid.UUID, session: AsyncSession = Depends(get_session)
) -> FileResponse:
    meeting = await _get_meeting(session, meeting_id)
    path = Path(meeting.audio_path or meeting.media_path)
    if not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "media file missing")
    return FileResponse(path)


@router.delete("/{meeting_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_meeting(
    meeting_id: uuid.UUID, session: AsyncSession = Depends(get_session)
) -> None:
    meeting = await _get_meeting(session, meeting_id)
    media_dir = Path(meeting.media_path).parent
    await session.delete(meeting)
    await session.commit()
    if media_dir.resolve().is_relative_to(get_settings().media_dir.resolve()):
        shutil.rmtree(media_dir, ignore_errors=True)
