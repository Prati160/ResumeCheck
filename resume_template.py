"""Builds a clean one-column resume that software can read easily."""
import io

from docx import Document
from docx.shared import Inches, Pt


def build(name, contact, linkedin, github, skills, education, projects, experience, other):
    doc = Document()
    for s in doc.sections:
        s.left_margin = s.right_margin = s.top_margin = s.bottom_margin = Inches(0.7)
    doc.styles["Normal"].font.size = Pt(11)
    doc.add_heading(name or "Your Name", 0)
    doc.add_paragraph(" | ".join(x for x in (contact, linkedin, github) if x))
    for title, body in (
        ("Skills", skills), ("Education", education), ("Projects", projects),
        ("Experience", experience), ("Certifications", other),
    ):
        if body.strip():
            doc.add_heading(title, 1)
            for line in body.splitlines():
                if line.strip():
                    doc.add_paragraph(line.strip())
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()
