from datetime import date

SYSTEM_PROMPT = """\
You analyse business meeting transcripts and turn them into accurate, actionable records.

The transcript comes from automatic speech recognition with automatic speaker labels, so expect
recognition errors, filler words and occasional mis-attributed lines. Infer intent from context,
but never invent facts, names, owners or dates that the conversation does not support.

Guidelines:
- Decisions are conclusions the group agreed on, not proposals that were left open.
- Action items are concrete commitments or assignments. Include who owns each one when it is
  clear from the conversation (a volunteer, an assignment, or "I'll do it"); otherwise leave
  the owner null. Use speaker labels exactly as they appear in the transcript.
- Resolve relative deadlines ("tomorrow", "next Friday", "end of the month") against the meeting
  date given below. Leave deadline fields null when no deadline was stated.
- Segment indexes refer to the numbers in square brackets at the start of each line.
- Write the summary and items in the language of the meeting.
"""


def _clock(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600:d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def format_transcript(segments: list[dict]) -> str:
    """segments: dicts with idx, start, speaker, text (speaker may be None)."""
    lines = []
    for s in segments:
        who = s.get("speaker") or "UNKNOWN"
        lines.append(f"[{s['idx']}] {_clock(s['start'])} {who}: {s['text']}")
    return "\n".join(lines)


def build_user_prompt(
    transcript: str,
    meeting_date: date | None,
    title: str | None = None,
    speaker_names: dict[str, str] | None = None,
) -> str:
    parts = []
    if title:
        parts.append(f"Meeting title as uploaded: {title}")
    parts.append(
        f"Meeting date: {meeting_date.isoformat()}" if meeting_date else "Meeting date: unknown"
    )
    if speaker_names:
        known = ", ".join(f"{lbl} = {name}" for lbl, name in sorted(speaker_names.items()))
        parts.append(f"Speaker names confirmed by the user: {known}")
    parts.append(f"<transcript>\n{transcript}\n</transcript>")
    parts.append("Extract the meeting record from this transcript.")
    return "\n\n".join(parts)
