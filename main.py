"""ResumeCheck backend. Run: uvicorn main:app --reload"""
import io
import re

import pdfplumber
from docx import Document
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="ResumeCheck")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

MAX_BYTES = 5 * 1024 * 1024

# Skill -> ways it may be written. Add more for your target roles.
SKILLS = {
    "Python": ["python"],
    "Java": ["java"],
    "C++": ["c++"],
    "JavaScript": ["javascript", "js"],
    "SQL": ["sql", "mysql", "postgresql"],
    "HTML": ["html", "html5"],
    "CSS": ["css", "css3"],
    "React": ["react", "react.js", "reactjs"],
    "Node.js": ["node.js", "nodejs"],
    "MongoDB": ["mongodb"],
    "REST APIs": ["rest api", "rest apis", "restful"],
    "Git": ["git", "github"],
    "Docker": ["docker"],
    "AWS": ["aws", "amazon web services"],
    "Linux": ["linux"],
    "Machine Learning": ["machine learning", "ml"],
    "Data Structures": ["data structures", "dsa"],
    "IoT": ["iot", "internet of things"],
}

HEADINGS = {
    "skills": ["skills", "technical skills"],
    "education": ["education", "academic qualifications"],
    "projects": ["projects", "academic projects", "personal projects"],
    "experience": ["experience", "work experience", "internships"],
    "other": ["certifications", "achievements", "summary", "objective", "hobbies"],
}


def extract_text(name: str, data: bytes) -> str:
    try:
        if name.endswith(".pdf"):
            with pdfplumber.open(io.BytesIO(data)) as pdf:
                return "\n".join(page.extract_text() or "" for page in pdf.pages)
        doc = Document(io.BytesIO(data))
        lines = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                lines += [cell.text for cell in row.cells]
        return "\n".join(lines)
    except Exception:
        raise HTTPException(400, "Could not read this file.")


def find_skills(text: str) -> set:
    # Links are ignored, so a github.com address does not count as knowing Git
    low = re.sub(r"\S*(github|linkedin)\.com\S*", " ", text.lower())
    return {
        skill
        for skill, names in SKILLS.items()
        if any(re.search(rf"(?<![\w+#]){re.escape(n)}(?![\w+#])", low) for n in names)
    }


def split_sections(text: str) -> dict:
    sections, current = {"header": ""}, None
    for line in text.splitlines():
        key = line.strip().lower().rstrip(":")
        match = next((s for s, names in HEADINGS.items() if key in names), None)
        if match:
            current = match
            sections.setdefault(current, "")
        elif current:
            sections[current] += line + "\n"
        else:
            sections["header"] += line + "\n"
    return sections


@app.post("/analyze")
async def analyze(
    resume: UploadFile = File(...),
    job_description: str = Form(..., min_length=30, max_length=10000),
    cgpa: float | None = Form(None, ge=0, le=10),
    min_cgpa: float | None = Form(None, ge=0, le=10),
):
    name = (resume.filename or "").lower()
    if not name.endswith((".pdf", ".docx")):
        raise HTTPException(400, "Upload a PDF or DOCX file.")
    data = await resume.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "File must be under 5 MB.")

    text = extract_text(name, data)
    if len(text.strip()) < 50:
        raise HTTPException(422, "No readable text found. Don't upload a scanned image.")

    sections = split_sections(text)
    required = find_skills(job_description)
    if not required:
        raise HTTPException(422, "No known skills found in the job description.")
    found = find_skills(text)
    matched, missing = required & found, required - found

    projects = sections.get("projects", "")
    project_skills = required & find_skills(projects)

    # Weights: skills 50, projects 25, education 15, format 10
    breakdown = {
        "skills": round(50 * len(matched) / len(required)),
        "projects": round(25 * len(project_skills) / len(required)),
        "education": 15 if sections.get("education", "").strip() else 0,
        "format": round(10 * len(sections.keys() & {"skills", "education", "projects"}) / 3),
    }
    score = sum(breakdown.values())

    suggestions = []
    for heading in ("skills", "education", "projects"):
        if heading not in sections:
            suggestions.append(f"Add a clear '{heading.title()}' heading.")
    if missing:
        suggestions.append(
            "If you genuinely have these skills, add them: " + ", ".join(sorted(missing))
            + ". If not, learn them first."
        )
    if projects and not re.search(r"\d+\s*(%|users|ms|seconds|records)", projects.lower()):
        suggestions.append("Add measurable results to your projects.")
    if not re.search(r"github\.com|linkedin\.com", text.lower()):
        suggestions.append("Add your GitHub or LinkedIn link.")
    for phrase in ("hardworking", "hard working", "team player", "quick learner"):
        if phrase in text.lower():
            suggestions.append(f"Replace '{phrase}' with an example that proves it.")

    verdict = "Likely shortlisted" if score >= 70 else "Borderline" if score >= 50 else "Likely rejected"
    if min_cgpa is not None:
        if cgpa is None:
            suggestions.append("Enter your CGPA to check eligibility.")
            verdict = "Eligibility not checked"
        elif cgpa < min_cgpa:
            verdict = "Likely rejected"
            suggestions.insert(0, f"CGPA {cgpa} is below the required {min_cgpa}.")

    return {
        "score": score,
        "verdict": verdict,
        "breakdown": breakdown,
        "matched_skills": sorted(matched),
        "missing_skills": sorted(missing),
        "suggestions": suggestions,
        "sections": sections,
        "resume_skills": sorted(found),
        "note": "Practice estimate only. Real screening systems differ.",
    }
