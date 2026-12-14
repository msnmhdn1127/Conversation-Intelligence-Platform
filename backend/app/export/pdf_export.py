import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    ListFlowable,
    ListItem,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.export.minutes import Minutes


def to_pdf(m: Minutes) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        title=m.title,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
    )
    ss = getSampleStyleSheet()
    body = ss["BodyText"]
    small = ParagraphStyle("small", parent=body, fontSize=9, leading=11)
    muted = ParagraphStyle("muted", parent=body, textColor=colors.HexColor("#555b64"))
    h1, h2 = ss["Heading2"], ss["Heading3"]
    p = lambda text, style=body: Paragraph(escape(text), style)  # noqa: E731

    flow = [Paragraph(escape(m.title), ss["Title"])]
    meta = f"Date: {m.meeting_date or 'unknown'} · Duration: {m.duration}"
    if m.language:
        meta += f" · Language: {m.language}"
    flow.append(p(meta, muted))
    if m.attendees:
        flow.append(p(f"Attendees: {', '.join(m.attendees)}", muted))

    def bullets(items, kind="bullet"):
        return ListFlowable(
            [ListItem(p(i)) for i in items],
            bulletType=kind,
            leftIndent=12,
            start="1" if kind == "1" else None,
        )

    flow += [Spacer(1, 6), p("Summary", h1), p(m.summary)]
    if m.key_points:
        flow += [p("Key points", h1), bullets(m.key_points)]
    flow.append(p("Decisions", h1))
    flow.append(bullets(m.decisions, "1") if m.decisions else p("None recorded."))

    flow.append(p("Action items", h1))
    if m.actions:
        rows = [[p(h, small) for h in ["Task", "Owner", "Deadline", "Priority", "Status"]]]
        for a in m.actions:
            rows.append(
                [
                    p(a.task, small),
                    p(a.owner, small),
                    p(a.deadline, small),
                    p(a.priority, small),
                    p("Done" if a.done else "Open", small),
                ]
            )
        width = doc.width
        t = Table(rows, colWidths=[width * f for f in (0.42, 0.18, 0.2, 0.1, 0.1)], repeatRows=1)
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2f7")),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d0d5dd")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        flow.append(t)
    else:
        flow.append(p("None recorded."))

    if m.open_questions:
        flow += [p("Open questions", h1), bullets(m.open_questions)]
    if m.topics:
        flow.append(p("Discussion", h1))
        for title, summary in m.topics:
            flow += [p(title, h2), p(summary)]
    if m.transcript:
        flow += [PageBreak(), p("Transcript", h1)]
        for t, who, text in m.transcript:
            flow.append(Paragraph(f"<b>{escape(t)} {escape(who)}:</b> {escape(text)}", small))

    doc.build(flow)
    return buf.getvalue()
