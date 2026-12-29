"""ResumeCheck screen. Run: streamlit run app.py"""
import io
import re

import requests
import streamlit as st
from docx import Document

import accounts
import bot
import proof
import resume_template
from main import find_skills

API = "http://127.0.0.1:8000/analyze"
AUTHOR = "Your Name"  # change this to your name
st.set_page_config(page_title="ResumeCheck", page_icon="📄")
state = st.session_state
state.setdefault("user", None)
state.setdefault("guest_used", False)
state.setdefault("result", None)
state.setdefault("job", None)
state.setdefault("proofs", {})
state.setdefault("chat", [])

st.title("📄 ResumeCheck")
st.caption("Check, fix and improve your resume. Practice estimate only.")
for col, step in zip(st.columns(3), ("1. Upload", "2. Check", "3. Fix")):
    col.info(f"**{step}**")


def analyze(filename, content, job):
    try:
        with st.spinner("Checking your resume..."):
            r = requests.post(API, files={"resume": (filename, content)}, data=job, timeout=60)
        if r.ok:
            return r.json()
        st.error(str(r.json().get("detail", "Something went wrong.")))
    except requests.RequestException:
        st.error("Cannot reach the backend. Is uvicorn running in the other terminal?")
    return None


# ---------- Login and trial ----------
with st.sidebar:
    if state.user:
        st.write(state.user)
        st.write(f"Free trial: {accounts.days_left(state.user)} day(s) left")
        if st.button("Log out"):
            state.clear()
            st.rerun()
    else:
        st.subheader("Log in")
        email = st.text_input("Email")
        password = st.text_input("Password", type="password")
        if st.button("Log in"):
            if accounts.log_in(email, password):
                state.user = email.strip().lower()
                st.rerun()
            st.error("Wrong email or password.")
        if st.button("Sign up (5 days free)"):
            error = accounts.sign_up(email, password)
            if error:
                st.error(error)
            else:
                state.user = email.strip().lower()
                st.rerun()

expired = bool(state.user) and accounts.days_left(state.user) == 0
if expired:
    st.warning("Your 5-day free trial has ended.")
    st.stop()

check, fix, ask, compare = st.tabs(["1. Check", "2. Fix my resume", "Ask AI", "Compare"])

# ---------- Check ----------
with check:
    resume = st.file_uploader("Your resume", type=["pdf", "docx"])
    jd = st.text_area("Job description (not sure? open the Ask AI tab)", max_chars=10000)
    left, right = st.columns(2)
    cgpa = left.number_input("Your CGPA (optional)", 0.0, 10.0, value=None)
    min_cgpa = right.number_input("Required CGPA (optional)", 0.0, 10.0, value=None)
    if st.button("Check my resume", type="primary"):
        if not state.user and state.guest_used:
            st.warning("You've used your free try. Sign up or log in from the sidebar.")
        elif not resume or len(jd.strip()) < 30:
            st.warning("Upload a resume and paste at least 30 characters of the job description.")
        else:
            job = {"job_description": jd}
            if cgpa is not None:
                job["cgpa"] = cgpa
            if min_cgpa is not None:
                job["min_cgpa"] = min_cgpa
            result = analyze(resume.name, resume.getvalue(), job)
            if result:
                state.result, state.job, state.proofs = result, job, {}
                if not state.user:
                    state.guest_used = True
                # Fill the Fix tab from the uploaded resume
                parts = result["sections"]
                lines = [x.strip() for x in parts["header"].splitlines() if x.strip()]
                header = " ".join(lines[1:])
                found = re.findall(r"[\w.+\-]+@[\w\-]+\.[\w.]+|\+?\d[\d \-]{8,}\d", header)
                state.f_name = lines[0] if lines else ""
                state.f_contact = " | ".join(found)
                state.f_linkedin = state.f_github = ""
                for key in ("skills", "education", "projects", "experience", "other"):
                    state["f_" + key] = parts.get(key, "").strip()
    if state.result:
        r = state.result
        st.divider()
        st.metric("Score", f"{r['score']} / 100")
        st.progress(r["score"] / 100)
        box = {"Likely shortlisted": st.success, "Likely rejected": st.error}
        box.get(r["verdict"], st.warning)(f"**{r['verdict']}**")

        left, right = st.columns(2)
        for col, title, key, colour in (
            (left, "Matched skills", "matched_skills", "green"),
            (right, "Missing skills", "missing_skills", "red"),
        ):
            col.write(f"**{title}**")
            col.markdown(" ".join(f":{colour}-badge[{s}]" for s in r[key]) or "None")

        st.write("**Where your marks come from**")
        for part, full in (("skills", 50), ("projects", 25), ("education", 15), ("format", 10)):
            got = r["breakdown"][part]
            st.progress(got / full, text=f"{part.title()}: {got} / {full}")

        if r["suggestions"]:
            st.write("**Suggestions**")
            for number, s in enumerate(r["suggestions"], 1):
                with st.expander(f"Suggestion {number}"):
                    st.write(s)

# ---------- Fix ----------
with fix:
    if not state.result:
        st.info("Check your resume first.")
    else:
        st.subheader("Add a missing skill (proof needed)")
        todo = [s for s in state.result["missing_skills"] if s not in state.proofs]
        if not todo:
            st.success("No missing skills left to add.")
        else:
            skill = st.selectbox("Which of these do you really know?", todo)
            title = st.text_input(f"Name of your {skill} project")
            did = st.text_area(f"What did you build, and how did you use {skill}?")
            repo = st.text_input("GitHub repository link")
            if st.button("Check proof and add"):
                if not title.strip() or len(did.strip()) < 30:
                    st.warning("Give the project name and at least 30 characters about it.")
                else:
                    ok, message = proof.check_repo(skill, repo)
                    if ok:
                        state.proofs[skill] = f"{title.strip()} ({skill}): {did.strip()} {repo.strip()}"
                        state.added = message
                        st.rerun()
                    st.error(message)
        if state.get("added"):
            st.success(state.pop("added"))
        if state.proofs:
            st.write("**Added with proof:**", ", ".join(state.proofs))

        st.subheader("Your resume in a clean template")
        st.caption("Read every box and correct anything that was picked up wrongly.")
        name = st.text_input("Name", key="f_name")
        contact = st.text_input("Email and phone", key="f_contact")
        linkedin = st.text_input("LinkedIn profile link", key="f_linkedin")
        github = st.text_input("GitHub profile link", key="f_github")
        boxes = {
            label: st.text_area(label, key="f_" + label.lower())
            for label in ("Skills", "Education", "Projects", "Experience", "Other")
        }
        if st.button("Create improved resume", type="primary"):
            typed = find_skills("\n".join([name, contact, *boxes.values()]))
            unproven = typed - set(state.result["resume_skills"]) - set(state.proofs)
            if unproven:
                st.warning("Add proof above first, or remove: " + ", ".join(sorted(unproven)))
            elif not proof.valid_linkedin(linkedin):
                st.warning("Add your LinkedIn link, like linkedin.com/in/yourname")
            elif not re.fullmatch(r"(https://)?(www\.)?github\.com/[\w\-]+/?", github.strip()):
                st.warning("Add your GitHub profile link, like github.com/yourname")
            else:
                skills = boxes["Skills"]
                if state.proofs:
                    skills += "\n" + ", ".join(state.proofs)
                projects = "\n".join([boxes["Projects"], *state.proofs.values()])
                file = resume_template.build(
                    name, contact, linkedin.strip(), github.strip(), skills,
                    boxes["Education"], projects, boxes["Experience"], boxes["Other"],
                )
                new = analyze("improved.docx", file, state.job)
                if new:
                    st.success(f"Score: {state.result['score']} → {new['score']} ({new['verdict']})")
                    st.write("**Preview**")
                    with st.container(border=True):
                        # st.text shows the words exactly as typed
                        st.text("\n".join(p.text for p in Document(io.BytesIO(file)).paragraphs))
                    st.download_button("Download resume (Word)", file, "resume.docx")

# ---------- AI bot ----------
with ask:
    st.caption("Ask how to find or write a job description, project or skill. Don't share private details.")
    for role, text in state.chat:
        st.chat_message(role).write(text)
    with st.form("ask", clear_on_submit=True):
        question = st.text_input("Your question")
        sent = st.form_submit_button("Ask")
    if sent and question.strip():
        if not state.user and len(state.chat) >= 10:
            st.warning("Log in to ask more questions.")
        else:
            state.chat.append(("user", question.strip()))
            state.chat.append(("assistant", bot.answer(state.chat)))
            st.rerun()

# ---------- Compare ----------
with compare:
    st.markdown(
        """
| Tool | Mainly for |
|---|---|
| **ResumeCheck** (this one) | Campus placement practice, with skills added only after proof |
| [Jobscan](https://www.jobscan.co/targeted-resume) | Comparing a resume with a job description |
| [Resume Worded](https://resumeworded.com/compare) | Resume scoring and suggestions |
| [Enhancv](https://enhancv.com) | Resume building and checking |
| [VisualCV](https://www.visualcv.com) | Resume building and checking |

Features and prices change, so check each website.
"""
    )

# ---------- Footer ----------
st.divider()
st.caption(
    f"Built by {AUTHOR}. Your resume is not saved by this app. "
    "AI chat questions are sent to Google if an API key is set."
)
