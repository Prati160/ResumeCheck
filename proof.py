"""Checks the proof a student gives before a skill is added."""
import re

import requests

# Skills that GitHub reports as a repository language
LANGUAGES = {"Python", "Java", "C++", "JavaScript", "HTML", "CSS"}


def valid_linkedin(url):
    return bool(re.fullmatch(r"(https://)?(www\.)?linkedin\.com/in/[\w\-%]+/?", url.strip()))


def check_repo(skill, url):
    """Returns (accepted, message)."""
    m = re.fullmatch(r"(?:https://)?(?:www\.)?github\.com/([\w.\-]+)/([\w.\-]+?)(?:\.git)?/?", url.strip())
    if not m:
        return False, "Enter a repository link like https://github.com/yourname/project"
    try:
        r = requests.get(f"https://api.github.com/repos/{m[1]}/{m[2]}/languages", timeout=15)
    except requests.RequestException:
        return False, "Could not reach GitHub. Try again."
    if r.status_code == 404:
        return False, "Repository not found. Is it public?"
    if not r.ok:
        return False, "GitHub could not check this now (it may be a request limit). Try later."
    if skill in LANGUAGES:
        if skill not in r.json():
            return False, f"This repository has no {skill} code."
        return True, f"GitHub shows {skill} code in this repository."
    return True, f"Repository exists. Be ready to show where you used {skill}."
