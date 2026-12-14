"""Dispatch pipeline jobs inline (dev/tests) or to the arq worker (Redis)."""

import uuid

from fastapi import BackgroundTasks

from app.config import get_settings
from app.db.session import get_sessionmaker
from app.pipeline.runner import Pipeline

_pipeline: Pipeline | None = None


def get_pipeline() -> Pipeline:
    global _pipeline
    if _pipeline is None:
        _pipeline = Pipeline()
    return _pipeline


def set_pipeline(p: Pipeline) -> None:
    global _pipeline
    _pipeline = p


async def run_pipeline(meeting_id: uuid.UUID) -> None:
    async with get_sessionmaker()() as session:
        await get_pipeline().process_meeting(session, meeting_id)


async def run_insights(meeting_id: uuid.UUID) -> None:
    from app.llm.service import generate_insights

    pipeline = get_pipeline()
    async with get_sessionmaker()() as session:
        extractor = pipeline.insights
        if extractor is not None:
            await generate_insights(session, meeting_id, extractor)


async def _enqueue(job: str, fn, meeting_id: uuid.UUID, background: BackgroundTasks) -> None:
    settings = get_settings()
    if settings.queue_backend == "arq":
        from arq import create_pool
        from arq.connections import RedisSettings

        pool = await create_pool(RedisSettings.from_dsn(settings.redis_url))
        try:
            await pool.enqueue_job(job, str(meeting_id))
        finally:
            await pool.aclose()
    else:
        background.add_task(fn, meeting_id)


async def enqueue_processing(meeting_id: uuid.UUID, background: BackgroundTasks) -> None:
    await _enqueue("process_meeting", run_pipeline, meeting_id, background)


async def enqueue_insights(meeting_id: uuid.UUID, background: BackgroundTasks) -> None:
    await _enqueue("generate_meeting_insights", run_insights, meeting_id, background)
