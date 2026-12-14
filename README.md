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

## Demo

Uploading [`samples/product_launch_sync.wav`](samples/product_launch_sync.wav), a 1:38 synthetic four-person meeting, gives the meeting list and detail views below. Claude found both decisions and all five action items with their deadlines, and the owner for four of the five (the screenshots task was left unassigned; compare with [`samples/product_launch_sync.md`](samples/product_launch_sync.md)).

![Meeting list](docs/images/meetings-list.png)

![Meeting detail with insights and transcript](docs/images/meeting-detail.png)

The exported minutes from the same run: [`samples/product_launch_sync_minutes.pdf`](samples/product_launch_sync_minutes.pdf).

This run had diarization turned off, so the transcript shows a single "Unknown" speaker and owners come from the names said in the meeting. With `ACI_HF_TOKEN` set, speakers are separated and the transcript is labelled per speaker.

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
| `backend/app/llm` | Claude extraction: schema, prompts, client, storage service |
| `backend/app/export` | Meeting minutes as Markdown, Word (python-docx) and PDF (ReportLab) |
| `backend/app/db` | SQLAlchemy models; migrations in `backend/alembic` |
| `backend/app/worker.py` | arq worker that runs the pipeline |
| `frontend/` | Angular app: upload, meeting list, transcript player, insights panel, minutes export |
| `eval/` | `aci-eval` CLI: AMI download, WER, CER, DER, RTF reports |
| `infra/` | Docker Compose for Postgres, Redis, API, worker, frontend |

## Quick start (Docker)

```bash
cp .env.example infra/.env          # add ACI_HF_TOKEN for diarization
docker compose -f infra/docker-compose.yml up --build
```

Open http://localhost:4200, upload an audio or video file, and the transcript appears when the worker finishes, followed by Claude's summary, decisions and action items. API docs: http://localhost:8000/docs.

Claude needs credentials: run `ant auth login` or set `ANTHROPIC_API_KEY`. Without them the transcript still works and the meeting shows why insights failed; generate them later from the meeting page.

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

## Meeting intelligence

After transcription, the worker sends the speaker-labelled transcript to Claude (`claude-opus-5-5`, effort `high`, structured outputs) and stores a validated record:

- summary, key points, topics with their start segment
- decisions with who made them
- action items with owner (a speaker or a named person), deadline as said and resolved to a date, priority
- open questions, overall and per-speaker sentiment
- likely speaker names, offered in the UI as one-click renames

Action items are rows of their own, so they can be ticked off, reassigned and re-dated. Minutes export at `GET /api/meetings/{id}/minutes?format=pdf|docx|md&transcript=true`. Configure with `ACI_INSIGHTS_MODEL`, `ACI_INSIGHTS_EFFORT` and `ACI_INSIGHTS_ENABLED`. Requests opt in to server-side refusal fallbacks (`fallbacks: "default"`).

## Evaluation on AMI

```bash
pip install -e backend[ml] -e eval
aci-eval prepare --split test --limit 4                 # audio, RTTM, UEM, manual words
aci-eval transcription --split test --limit 4 --whisper-model small
aci-eval insights --split test --limit 4                # needs Claude credentials
```

Each run writes `eval/reports/transcription-<split>-<time>/` with `results.json`, `report.md`, per-meeting hypothesis text and RTTM files.

| Metric | Reference | Implementation |
| --- | --- | --- |
| WER, CER | AMI manual words (NXT v1.6.2) | `jiwer`, after lowercasing, removing punctuation and fillers; corpus-level WER |
| DER | Full-corpus-ASR "only words" RTTM + UEM ([setup](https://github.com/pyannote/AMI-diarization-setup)) | `pyannote.metrics`, no collar, overlap scored by default |
| RTF | — | processing time / audio duration, total and per stage |
| Action item F1, decision F1 | `actions` and `decisions` of the AMI abstractive summaries | One-to-one matching by a Claude judge (`--matcher judge`, default) or ROUGE-L (`--matcher lexical`); micro precision, recall, F1 |
| Summary quality | `abstract` of the AMI abstractive summaries | ROUGE-1/2/L F1 plus judge scores (coverage, accuracy, conciseness, 1 to 5) |
| Time to first token | — | milestone 3 |

## Roadmap

1. **M1 Foundation and offline transcription** (done): upload, FFmpeg, multilingual Faster-Whisper, pyannote diarization, speaker-attributed transcript, Angular viewer, WER/CER/DER/RTF on AMI.
2. **M2 Meeting intelligence** (done): Claude summary, decisions, action items, owners, deadlines, topics, sentiment, minutes, Word/PDF export.
3. **M3 Real-time**: WebSocket streaming, partial transcripts, live notes, TTFT.
4. **M4 Search, speakers, voice**: full-text and semantic search, voice-profile speaker identification, TTS, analytics dashboard.
5. **M5 Hardening and report**: auth, load test, full AMI benchmark report.

## License

Released under the [MIT License](LICENSE).
