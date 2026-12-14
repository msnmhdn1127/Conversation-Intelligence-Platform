"""Meeting minutes: one document model rendered to Markdown, Word and PDF."""

from dataclasses import dataclass, field
from datetime import date

from app.db.models import ActionStatus, Meeting


@dataclass
class MinutesAction:
    task: str
    owner: str
    deadline: str
    priority: str
    done: bool


@dataclass
class Minutes:
    title: str
    meeting_date: date | None
    duration: str
    language: str | None
    attendees: list[str]
    summary: str
    key_points: list[str] = field(default_factory=list)
    decisions: list[str] = field(default_factory=list)
    actions: list[MinutesAction] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)
    topics: list[tuple[str, str]] = field(default_factory=list)
    transcript: list[tuple[str, str, str]] = field(default_factory=list)  # time, speaker, text


def _clock(seconds: float | None) -> str:
    if seconds is None:
        return "unknown"
    s = int(seconds)
    h, m, sec = s // 3600, s % 3600 // 60, s % 60
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def build_minutes(meeting: Meeting, include_transcript: bool = False) -> Minutes:
    """Expects speakers, segments, insights and action_items loaded on the meeting."""
    names = {s.id: s.display_name or s.label for s in meeting.speakers}
    label_names = {s.label: s.display_name or s.label for s in meeting.speakers}
    data = meeting.insights.data if meeting.insights else {}

    actions = []
    for a in meeting.action_items:
        owner = (
            (names.get(a.owner_speaker_id) if a.owner_speaker_id else None)
            or a.owner_name
            or "Unassigned"
        )
        if a.deadline_date:
            deadline = a.deadline_date.isoformat()
            if a.deadline_text:
                deadline += f" ({a.deadline_text})"
        else:
            deadline = a.deadline_text or "None set"
        actions.append(
            MinutesAction(a.task, owner, deadline, a.priority, a.status == ActionStatus.done)
        )

    decisions = []
    for d in data.get("decisions", []):
        who = ", ".join(label_names.get(x, x) for x in d.get("decided_by", []))
        decisions.append(f"{d['text']}" + (f" ({who})" if who else ""))

    return Minutes(
        title=meeting.title,
        meeting_date=meeting.meeting_date or meeting.created_at.date(),
        duration=_clock(meeting.duration_s),
        language=meeting.language,
        attendees=[s.display_name or s.label for s in meeting.speakers],
        summary=data.get("summary") or "No summary available yet.",
        key_points=list(data.get("key_points", [])),
        decisions=decisions,
        actions=actions,
        open_questions=list(data.get("open_questions", [])),
        topics=[(t["title"], t["summary"]) for t in data.get("topics", [])],
        transcript=[
            (_clock(s.start), names.get(s.speaker_id, "Unknown"), s.text) for s in meeting.segments
        ]
        if include_transcript
        else [],
    )


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def to_markdown(m: Minutes) -> str:
    out = [f"# {m.title}", ""]
    out.append(
        f"**Date:** {m.meeting_date or 'unknown'} · **Duration:** {m.duration}"
        + (f" · **Language:** {m.language}" if m.language else "")
    )
    if m.attendees:
        out.append(f"**Attendees:** {', '.join(m.attendees)}")
    out += ["", "## Summary", "", m.summary, ""]
    if m.key_points:
        out += ["## Key points", ""] + [f"- {p}" for p in m.key_points] + [""]
    out += ["## Decisions", ""]
    out += [f"{i}. {d}" for i, d in enumerate(m.decisions, 1)] or ["None recorded."]
    out += ["", "## Action items", ""]
    if m.actions:
        out += [
            "| Task | Owner | Deadline | Priority | Status |",
            "| --- | --- | --- | --- | --- |",
        ]
        for a in m.actions:
            status = "Done" if a.done else "Open"
            out.append(
                f"| {_cell(a.task)} | {_cell(a.owner)} | {_cell(a.deadline)} "
                f"| {a.priority} | {status} |"
            )
    else:
        out.append("None recorded.")
    if m.open_questions:
        out += ["", "## Open questions", ""] + [f"- {q}" for q in m.open_questions]
    if m.topics:
        out += ["", "## Discussion", ""]
        for title, summary in m.topics:
            out += [f"### {title}", "", summary, ""]
    if m.transcript:
        out += ["", "## Transcript", ""]
        out += [f"**{t} {who}:** {text}  " for t, who, text in m.transcript]
    return "\n".join(out).rstrip() + "\n"
