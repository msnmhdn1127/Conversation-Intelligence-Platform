"""arq worker: `arq app.worker.WorkerSettings`."""

import uuid

from arq.connections import RedisSettings

from app.config import get_settings
from app.jobs import run_insights, run_pipeline


async def process_meeting(ctx: dict, meeting_id: str) -> None:
    await run_pipeline(uuid.UUID(meeting_id))


async def generate_meeting_insights(ctx: dict, meeting_id: str) -> None:
    await run_insights(uuid.UUID(meeting_id))


class WorkerSettings:
    functions = [process_meeting, generate_meeting_insights]
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    max_jobs = 1  # speech models are memory hungry; scale with more worker replicas
    job_timeout = 6 * 3600
