# AI Conversation Intelligence

Turn recorded and live business meetings into searchable, speaker-labelled transcripts and actionable insights: summaries, decisions, action items with owners and deadlines, sentiment and analytics. Every component is evaluated on the [AMI Meeting Corpus](https://groups.inf.ed.ac.uk/ami/corpus/).

| Layer | Technology |
| --- | --- |
| Speech-to-text | Faster-Whisper (Whisper models, multilingual, word timestamps) |
| Speaker diarization | pyannote.audio (`pyannote/speaker-diarization-community-1`) |
| LLM | Claude (`claude-sonnet-5-5` extraction, `claude-haiku-5-5` live notes, `claude-opus-5-5` evaluation judge) |
| Audio | FFmpeg, Librosa |
| Backend | FastAPI, SQLAlchemy, Alembic, arq (Redis) |
| Database | PostgreSQL (pgvector for semantic search) |
| Frontend | Angular |
| Real-time | WebSocket |
| Text-to-speech | Piper, Azure Speech |

## Architecture

```
Angular app ──REST/WebSocket──> FastAPI ──> Redis job queue ──> worker
                                   │                             │
                                   │      Audio prep (FFmpeg) → Transcribe (Faster-Whisper)
                                   │      → Diarize (pyannote) → Align words to speakers → Claude
                                   ▼                             ▼
                              PostgreSQL + pgvector  <───────────┘
```

Uploaded files and live audio share one pipeline (`backend/app/pipeline`), so batch and streaming results agree and each stage is timed for real-time-factor reporting.

## Repository layout

| Path | Contents |
| --- | --- |
| `backend/app/api` | REST routes: upload, meetings, transcripts, speakers, audio |
| `backend/app/pipeline` | `audio`, `asr`, `diarization`, `align`, `runner` |
| `backend/app/db` | SQLAlchemy models; migrations in `backend/alembic` |
| `backend/app/worker.py` | arq worker that runs the pipeline |
| `frontend/` | Angular app: upload, meeting list, transcript player with speaker talk time |
| `eval/` | `aci-eval` CLI: AMI download, WER, CER, DER, RTF reports |
| `infra/` | Docker Compose for Postgres, Redis, API, worker, frontend |

## Quick start (Docker)

```bash
cp .env.example infra/.env          # add ACI_HF_TOKEN for diarization
docker compose -f infra/docker-compose.yml up --build
```

Open http://localhost:4200, upload an audio or video file, and the transcript appears when the worker finishes. API docs: http://localhost:8000/docs.

Diarization uses a gated model: accept the terms of [pyannote/speaker-diarization-community-1](https://huggingface.co/pyannote/speaker-diarization-community-1) and set `ACI_HF_TOKEN`. Set `ACI_DIARIZATION_ENABLED=false` to transcribe without speakers.

## Local development

```bash
# Backend (Python 3.11+, FFmpeg on PATH, Postgres running)
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev,ml]"
alembic upgrade head
uvicorn app.main:app --reload          # ACI_QUEUE_BACKEND=inline runs jobs in-process
pytest                                  # uses SQLite and fake models; no GPU or downloads

# Frontend
cd frontend && npm install && npm start  # http://localhost:4200, proxies /api to :8000
```

## Evaluation on AMI

```bash
pip install -e backend[ml] -e eval
aci-eval prepare --split test --limit 4                 # audio, RTTM, UEM, manual words
aci-eval transcription --split test --limit 4 --whisper-model small
```

Each run writes `eval/reports/transcription-<split>-<time>/` with `results.json`, `report.md`, per-meeting hypothesis text and RTTM files.

| Metric | Reference | Implementation |
| --- | --- | --- |
| WER, CER | AMI manual words (NXT v1.6.2) | `jiwer`, after lowercasing, removing punctuation and fillers; corpus-level WER |
| DER | Full-corpus-ASR "only words" RTTM + UEM ([setup](https://github.com/pyannote/AMI-diarization-setup)) | `pyannote.metrics`, no collar, overlap scored by default |
| RTF | — | processing time / audio duration, total and per stage |
| Summary quality, action item F1 | AMI abstractive summaries | milestone 2 |
| Time to first token | — | milestone 3 |

## Roadmap

1. **M1 Foundation and offline transcription** (this release): upload, FFmpeg, multilingual Faster-Whisper, pyannote diarization, speaker-attributed transcript, Angular viewer, WER/CER/DER/RTF on AMI.
2. **M2 Meeting intelligence**: Claude summary, decisions, action items, owners, deadlines, topics, sentiment, minutes, Word/PDF export.
3. **M3 Real-time**: WebSocket streaming, partial transcripts, live notes, TTFT.
4. **M4 Search, speakers, voice**: full-text and semantic search, voice-profile speaker identification, TTS, analytics dashboard.
5. **M5 Hardening and report**: auth, load test, full AMI benchmark report.
