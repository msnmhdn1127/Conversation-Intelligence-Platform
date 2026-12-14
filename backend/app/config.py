from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="ACI_", extra="ignore")

    database_url: str = "postgresql+asyncpg://aci:aci@localhost:5432/aci"
    redis_url: str = "redis://localhost:6379/0"
    # "inline" runs the pipeline in the API process (dev, tests); "arq" enqueues to the worker.
    queue_backend: str = "inline"
    media_dir: Path = Path("data/media")
    max_upload_mb: int = 1024

    # Speech-to-text
    whisper_model: str = "small"
    whisper_device: str = "auto"  # auto | cpu | cuda
    whisper_compute_type: str = "default"  # e.g. int8 on CPU, float16 on GPU
    whisper_beam_size: int = 5

    # Diarization (gated model: accept its terms on Hugging Face and set HF_TOKEN)
    diarization_model: str = "pyannote/speaker-diarization-community-1"
    hf_token: str | None = None
    diarization_enabled: bool = True

    # Meeting intelligence (Claude). Credentials come from ANTHROPIC_API_KEY or `ant auth login`.
    insights_enabled: bool = True
    insights_model: str = "claude-opus-5-5"
    insights_effort: str = "high"  # low | medium | high | xhigh | max
    insights_max_tokens: int = 16000


@lru_cache
def get_settings() -> Settings:
    return Settings()
