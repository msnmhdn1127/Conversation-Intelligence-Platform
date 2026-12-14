import io
import json

import httpx2
import pytest
from docx import Document

from app.llm.client import ClaudeInsightsExtractor, InsightsError
from app.llm.schemas import MeetingInsights
from app.llm.service import sanitize
from tests.conftest import SAMPLE_INSIGHTS


async def _upload(client, wav, **data):
    with wav.open("rb") as f:
        r = await client.post("/api/meetings", files={"file": ("m.wav", f, "audio/wav")}, data=data)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_pipeline_generates_insights_and_action_items(client, sample_wav, extractor):
    mid = await _upload(client, sample_wav, title="Kickoff", meeting_date="2026-12-14")
    meeting = (await client.get(f"/api/meetings/{mid}")).json()
    assert meeting["insights_status"] == "completed"
    assert meeting["meeting_date"] == "2026-12-14"

    call = extractor.calls[0]
    assert str(call["date"]) == "2026-12-14" and call["title"] == "Kickoff"
    assert [s["speaker"] for s in call["segments"]] == ["SPEAKER_00", "SPEAKER_01"]

    ins = (await client.get(f"/api/meetings/{mid}/insights")).json()
    assert ins["model"] == "claude-opus-5-5"
    assert ins["data"]["summary"].startswith("The team")
    assert ins["data"]["overall_sentiment_score"] == 1.0  # clamped
    first, second = ins["action_items"]
    assert first["owner"] == "SPEAKER_01" and first["deadline_date"] == "2026-12-18"
    assert second["owner_speaker_id"] is None and second["owner"] == "Sam"
    assert second["deadline_date"] is None and second["segment_idx"] == 0


async def test_owner_shows_renamed_speaker_and_items_can_be_updated(client, sample_wav):
    mid = await _upload(client, sample_wav)
    t = (await client.get(f"/api/meetings/{mid}/transcript")).json()
    dana = t["speakers"][1]["id"]
    await client.patch(f"/api/meetings/{mid}/speakers/{dana}", json={"display_name": "Dana"})
    items = (await client.get(f"/api/meetings/{mid}/insights")).json()["action_items"]
    assert items[0]["owner"] == "Dana"

    item = items[1]["id"]
    r = await client.patch(
        f"/api/meetings/{mid}/action-items/{item}",
        json={"status": "done", "owner_speaker_id": dana, "deadline_date": "2026-12-20"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "done" and body["owner"] == "Dana"
    assert body["deadline_date"] == "2026-12-20"

    r = await client.patch(
        f"/api/meetings/{mid}/action-items/{item}", json={"clear_deadline": True}
    )
    assert r.json()["deadline_date"] is None


async def test_insights_failure_keeps_transcript(client, sample_wav, extractor):
    extractor.fail = True
    mid = await _upload(client, sample_wav)
    meeting = (await client.get(f"/api/meetings/{mid}")).json()
    assert meeting["status"] == "completed"
    assert meeting["insights_status"] == "failed"
    assert "ANTHROPIC_API_KEY" in meeting["insights_error"]

    extractor.fail = False
    r = await client.post(f"/api/meetings/{mid}/insights")
    assert r.status_code == 202
    assert (await client.get(f"/api/meetings/{mid}/insights")).json()["status"] == "completed"


async def test_regenerate_passes_confirmed_speaker_names(client, sample_wav, extractor):
    mid = await _upload(client, sample_wav)
    t = (await client.get(f"/api/meetings/{mid}/transcript")).json()
    spk = t["speakers"][0]["id"]
    await client.patch(f"/api/meetings/{mid}/speakers/{spk}", json={"display_name": "Ali"})
    await client.post(f"/api/meetings/{mid}/insights")
    assert extractor.calls[-1]["names"] == {"SPEAKER_00": "Ali"}
    # Regenerating replaces rather than duplicates action items.
    items = (await client.get(f"/api/meetings/{mid}/insights")).json()["action_items"]
    assert len(items) == 2


@pytest.mark.parametrize("fmt", ["md", "docx", "pdf"])
async def test_minutes_export(client, sample_wav, fmt):
    mid = await _upload(client, sample_wav, title="Kickoff")
    r = await client.get(f"/api/meetings/{mid}/minutes", params={"format": fmt, "transcript": True})
    assert r.status_code == 200, r.text
    assert f'minutes.{fmt}"' in r.headers["content-disposition"]
    if fmt == "md":
        text = r.text
        assert "## Action items" in text and "Send the agenda" in text and "Let's start" in text
    elif fmt == "docx":
        doc = Document(io.BytesIO(r.content))
        text = "\n".join(p.text for p in doc.paragraphs)
        assert "Kickoff" in text and "Start the project now." in text
        assert doc.tables[0].rows[1].cells[0].text == "Send the agenda"
    else:
        assert r.content.startswith(b"%PDF")


def test_sanitize_drops_bad_references():
    ins = sanitize(MeetingInsights.model_validate(SAMPLE_INSIGHTS), {"SPEAKER_00", "SPEAKER_01"}, 2)
    assert ins.action_items[1].owner_speaker is None
    assert ins.action_items[1].deadline_date is None
    assert ins.action_items[1].segment == 0
    assert ins.overall_sentiment_score == 1.0


def _claude_reply(payload: dict) -> dict:
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-opus-5-5",
        "content": [{"type": "text", "text": json.dumps(payload)}],
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {"input_tokens": 1200, "output_tokens": 300},
    }


async def test_claude_extractor_request_and_parsing():
    import anthropic

    seen = {}

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen["body"] = json.loads(request.content)
        seen["beta"] = request.headers.get("anthropic-beta", "")
        return httpx2.Response(200, json=_claude_reply(SAMPLE_INSIGHTS))

    ex = ClaudeInsightsExtractor(model="claude-opus-5-5", effort="high")
    ex.client = anthropic.AsyncAnthropic(
        api_key="test", http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    )
    from datetime import date

    result = await ex.extract(
        [{"idx": 0, "start": 0.0, "speaker": "SPEAKER_00", "text": "Let's start."}],
        date(2026, 12, 14),
        "Kickoff",
    )
    body = seen["body"]
    assert body["model"] == "claude-opus-5-5"
    assert body["fallbacks"] == "default"
    assert "server-side-fallback-2026-07-01" in seen["beta"]
    assert body["output_config"]["effort"] == "high"
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert "thinking" not in body and "temperature" not in body
    prompt = body["messages"][0]["content"]
    assert "Meeting date: 2026-12-14" in prompt and "[0] 0:00:00 SPEAKER_00: Let's start." in prompt
    assert result.insights.action_items[0].task == "Send the agenda"
    assert result.usage == {"input_tokens": 1200, "output_tokens": 300}


async def test_claude_extractor_reports_refusal():
    import anthropic

    reply = _claude_reply({}) | {
        "content": [],
        "stop_reason": "refusal",
        "stop_details": {"type": "refusal", "category": "cyber", "explanation": None},
    }
    ex = ClaudeInsightsExtractor()
    ex.client = anthropic.AsyncAnthropic(
        api_key="test",
        http_client=httpx2.AsyncClient(
            transport=httpx2.MockTransport(lambda r: httpx2.Response(200, json=reply))
        ),
    )
    with pytest.raises(InsightsError, match="declined"):
        await ex.extract([{"idx": 0, "start": 0, "speaker": None, "text": "hi"}], None)
