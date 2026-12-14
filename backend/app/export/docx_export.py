import io

from docx import Document
from docx.shared import Pt, RGBColor

from app.export.minutes import Minutes


def to_docx(m: Minutes) -> bytes:
    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(11)
    doc.add_heading(m.title, level=0)

    meta = doc.add_paragraph()
    meta_text = f"Date: {m.meeting_date or 'unknown'}    Duration: {m.duration}"
    if m.language:
        meta_text += f"    Language: {m.language}"
    run = meta.add_run(meta_text)
    run.font.color.rgb = RGBColor(0x55, 0x5B, 0x64)
    if m.attendees:
        doc.add_paragraph(f"Attendees: {', '.join(m.attendees)}")

    doc.add_heading("Summary", level=1)
    doc.add_paragraph(m.summary)

    if m.key_points:
        doc.add_heading("Key points", level=1)
        for p in m.key_points:
            doc.add_paragraph(p, style="List Bullet")

    doc.add_heading("Decisions", level=1)
    if m.decisions:
        for d in m.decisions:
            doc.add_paragraph(d, style="List Number")
    else:
        doc.add_paragraph("None recorded.")

    doc.add_heading("Action items", level=1)
    if m.actions:
        table = doc.add_table(rows=1, cols=5)
        table.style = "Light Grid Accent 1"
        for cell, text in zip(
            table.rows[0].cells, ["Task", "Owner", "Deadline", "Priority", "Status"], strict=True
        ):
            cell.text = text
        for a in m.actions:
            row = table.add_row().cells
            values = [a.task, a.owner, a.deadline, a.priority, "Done" if a.done else "Open"]
            for cell, text in zip(row, values, strict=True):
                cell.text = text
    else:
        doc.add_paragraph("None recorded.")

    if m.open_questions:
        doc.add_heading("Open questions", level=1)
        for q in m.open_questions:
            doc.add_paragraph(q, style="List Bullet")

    if m.topics:
        doc.add_heading("Discussion", level=1)
        for title, summary in m.topics:
            doc.add_heading(title, level=2)
            doc.add_paragraph(summary)

    if m.transcript:
        doc.add_page_break()
        doc.add_heading("Transcript", level=1)
        for t, who, text in m.transcript:
            p = doc.add_paragraph()
            p.add_run(f"{t}  {who}: ").bold = True
            p.add_run(text)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
