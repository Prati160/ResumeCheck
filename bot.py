"""AI helper. Uses Gemini if GEMINI_API_KEY is set, else built-in answers."""
import os

import requests

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
RULES = (
    "You help students prepare resumes for campus placements. Answer in short, simple language. "
    "Never suggest claiming skills, projects or results the student does not have."
)
BUILT_IN = {
    "job description": "A job description lists the role, required skills and eligibility. Copy it from the "
    "company's placement notice or careers page. Example: 'Software trainee. B.Tech CSE/IT, CGPA 7 or above. "
    "Skills: Python, SQL, Git and Data Structures.'",
    "project": "Write what you built, the tools you used and a result. Example: 'Built an attendance system "
    "in Python and SQL' (add a number only if you measured it).",
    "skill": "List only skills you can explain in an interview, and show each one in a project.",
    "github": "Create a free GitHub account, make a public repository, upload your code and add a README.",
    "linkedin": "Your profile link looks like linkedin.com/in/yourname. Copy it from your profile page.",
}


def answer(history):
    """history is a list of (role, text), where role is 'user' or 'assistant'."""
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        question = history[-1][1].lower()
        for word, reply in BUILT_IN.items():
            if word in question:
                return reply
        return "Basic mode: ask me about job description, project, skill, GitHub or LinkedIn."
    contents = [
        {"role": "user" if role == "user" else "model", "parts": [{"text": text}]}
        for role, text in history[-10:]
    ]
    try:
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
            headers={"x-goog-api-key": key},
            json={"system_instruction": {"parts": [{"text": RULES}]}, "contents": contents},
            timeout=60,
        )
        r.raise_for_status()
        parts = r.json()["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts)
    except (requests.RequestException, KeyError, IndexError, ValueError):
        return "The AI service did not answer. Check your API key and limit, then try again."
