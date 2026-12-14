async def test_health(client):
    r = await client.get("/api/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


async def test_upload_processes_into_speaker_transcript(client, sample_wav):
    with sample_wav.open("rb") as f:
        r = await client.post(
            "/api/meetings",
            files={"file": ("standup.wav", f, "audio/wav")},
            data={"title": "Standup"},
        )
    assert r.status_code == 201, r.text
    meeting_id = r.json()["id"]

    # Inline backend runs the pipeline as a background task before the response returns.
    r = await client.get(f"/api/meetings/{meeting_id}")
    body = r.json()
    assert body["status"] == "completed", body
    assert body["language"] == "en"
    assert abs(body["duration_s"] - 3.0) < 0.1
    assert {"audio", "asr", "diarization", "align", "total", "rtf"} <= set(body["timings"])

    r = await client.get(f"/api/meetings/{meeting_id}/transcript")
    t = r.json()
    assert [s["label"] for s in t["speakers"]] == ["SPEAKER_00", "SPEAKER_01"]
    assert [(s["speaker"], s["text"]) for s in t["segments"]] == [
        ("SPEAKER_00", "Let's start now."),
        ("SPEAKER_01", "Sounds good."),
    ]

    spk = t["speakers"][1]["id"]
    r = await client.patch(
        f"/api/meetings/{meeting_id}/speakers/{spk}", json={"display_name": "Dana"}
    )
    assert r.status_code == 200
    t = (await client.get(f"/api/meetings/{meeting_id}/transcript")).json()
    assert t["segments"][1]["speaker"] == "Dana"

    r = await client.get(f"/api/meetings/{meeting_id}/audio")
    assert r.status_code == 200 and r.content[:4] == b"RIFF"


async def test_video_upload_extracts_audio(client, tmp_path):
    import subprocess

    video = tmp_path / "clip.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=64x64:d=2",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=300:duration=2",
            "-shortest",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(video),
        ],
        check=True,
    )
    with video.open("rb") as f:
        r = await client.post("/api/meetings", files={"file": ("clip.mp4", f, "video/mp4")})
    mid = r.json()["id"]
    assert (await client.get(f"/api/meetings/{mid}")).json()["status"] == "completed"


async def test_rejects_unsupported_type(client, tmp_path):
    p = tmp_path / "notes.txt"
    p.write_text("hello")
    with p.open("rb") as f:
        r = await client.post("/api/meetings", files={"file": ("notes.txt", f, "text/plain")})
    assert r.status_code == 415


async def test_corrupt_media_marks_meeting_failed(client, tmp_path):
    p = tmp_path / "broken.wav"
    p.write_bytes(b"not really audio")
    with p.open("rb") as f:
        r = await client.post("/api/meetings", files={"file": ("broken.wav", f, "audio/wav")})
    body = (await client.get(f"/api/meetings/{r.json()['id']}")).json()
    assert body["status"] == "failed" and "ffmpeg" in body["error"]


async def test_list_and_delete(client, sample_wav):
    with sample_wav.open("rb") as f:
        mid = (await client.post("/api/meetings", files={"file": ("a.wav", f)})).json()["id"]
    assert [m["id"] for m in (await client.get("/api/meetings")).json()] == [mid]
    assert (await client.delete(f"/api/meetings/{mid}")).status_code == 204
    assert (await client.get(f"/api/meetings/{mid}")).status_code == 404
