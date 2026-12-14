"""Audio preparation with FFmpeg: any audio or video file -> 16 kHz mono WAV."""

import json
import shutil
import subprocess
from pathlib import Path

TARGET_SAMPLE_RATE = 16_000


class AudioError(RuntimeError):
    pass


def _require(binary: str) -> str:
    path = shutil.which(binary)
    if path is None:
        raise AudioError(f"{binary} not found on PATH; install FFmpeg")
    return path


def normalize_audio(src: Path, dst: Path, sample_rate: int = TARGET_SAMPLE_RATE) -> Path:
    """Extract the first audio stream, downmix to mono and resample to 16 kHz PCM WAV."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        _require("ffmpeg"),
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(src),
        "-vn",
        "-ac",
        "1",
        "-ar",
        str(sample_rate),
        "-c:a",
        "pcm_s16le",
        str(dst),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise AudioError(f"ffmpeg failed: {proc.stderr.strip()[:500]}")
    return dst


def probe_duration(path: Path) -> float:
    cmd = [
        _require("ffprobe"),
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise AudioError(f"ffprobe failed: {proc.stderr.strip()[:500]}")
    try:
        return float(json.loads(proc.stdout)["format"]["duration"])
    except (KeyError, ValueError) as exc:
        raise AudioError("could not read media duration") from exc


def has_audio_stream(path: Path) -> bool:
    cmd = [
        _require("ffprobe"),
        "-v",
        "error",
        "-select_streams",
        "a",
        "-show_entries",
        "stream=index",
        "-of",
        "json",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        return False
    return bool(json.loads(proc.stdout or "{}").get("streams"))
