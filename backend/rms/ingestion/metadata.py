import re

_YEARS = r"(\d+(?:\.\d+)?)"

JD_EXPERIENCE_PATTERNS = (
    rf"\b(?:minimum|min\.?|at least)\s*{_YEARS}\s*\+?\s*(?:years|yrs)\b",
    rf"\b{_YEARS}\s*\+\s*(?:years|yrs)\b",
    rf"\b{_YEARS}\s*(?:years|yrs)\s+(?:of\s+)?(?:relevant\s+)?experience\s+required\b",
)

RESUME_EXPERIENCE_PATTERNS = (
    rf"\b{_YEARS}\s*\+?\s*(?:years|yrs)\s+(?:of\s+)?(?:total\s+|overall\s+|professional\s+)?experience\b",
    rf"\b(?:total|overall)\s+experience\s*[:\-]?\s*{_YEARS}\s*(?:years|yrs)\b",
    rf"\bexperience\s+of\s+{_YEARS}\s*(?:years|yrs)\b",
)

EMAIL_PATTERN = r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"

NAME_WORD = r"[A-Z][a-zA-Z'\-]*\.?"
NAME_PATTERN = rf"{NAME_WORD}(?:\s+{NAME_WORD}){{1,3}}"
NAME_LABEL_PATTERN = rf"^\s*(?:name|candidate name|full name)\s*[:\-]\s*({NAME_PATTERN})\s*$"
JOB_TITLE_LABEL_PATTERN = r"^\s*(?:job title|position|role|designation|title)\s*[:\-]\s*(.{3,80}?)\s*$"
# Header lines that look like a name but are document labels.
NOT_A_NAME = {"resume", "curriculum vitae", "cv", "profile", "job description", "job summary", "about me"}
ROLE_WORDS = re.compile(
    r"\b(?:engineer|developer|manager|analyst|scientist|consultant|architect|designer|lead|intern|specialist|"
    r"administrator|executive|officer|associate|director|resume|curriculum)\b",
    re.IGNORECASE,
)
NOT_A_TITLE = {"job description", "job summary", "about the role", "about us", "overview", "responsibilities"}


def _first_number(patterns, text):
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return float(match.group(1))
    return None


def get_jd_experience(text: str) -> float | None:
    return _first_number(JD_EXPERIENCE_PATTERNS, text)


def get_resume_experience(text: str) -> float | None:
    # The professional summary near the top states total experience most reliably.
    return _first_number(RESUME_EXPERIENCE_PATTERNS, "\n".join(text.splitlines()[:30]))


def get_candidate_email(text: str) -> str | None:
    header = "\n".join(text.splitlines()[:20])
    matches = re.findall(EMAIL_PATTERN, header) or re.findall(EMAIL_PATTERN, text)
    return matches[0] if matches else None


def get_candidate_name(text: str) -> str | None:
    """A labelled name anywhere in the header, else the first header line that reads like a name."""
    header = [line.strip() for line in text.splitlines()[:8] if line.strip()]
    for line in header:
        match = re.match(NAME_LABEL_PATTERN, line, re.IGNORECASE)
        if match:
            return match.group(1)
    for line in header[:3]:
        if line.lower() in NOT_A_NAME or "@" in line or any(ch.isdigit() for ch in line) or ROLE_WORDS.search(line):
            continue
        if re.fullmatch(NAME_PATTERN, line):
            return line
    return None


def get_job_title(text: str) -> str | None:
    """A labelled title anywhere in the first lines, else a short first line."""
    lines = [line.strip() for line in text.splitlines()[:15] if line.strip()]
    for line in lines:
        match = re.match(JOB_TITLE_LABEL_PATTERN, line, re.IGNORECASE)
        if match:
            return match.group(1)
    for line in lines[:2]:
        if line.lower().rstrip(":") in NOT_A_TITLE:
            continue
        if len(line.split()) <= 8 and not line.endswith(".") and "@" not in line:
            return line
    return None


def build_candidate_metadata(jd_text: str, resume_text: str) -> dict:
    jd_min_years = get_jd_experience(jd_text)
    candidate_years = get_resume_experience(resume_text)

    if jd_min_years is None or candidate_years is None:
        status = "REVIEW_REQUIRED"
    elif candidate_years >= jd_min_years:
        status = "MEETS_MINIMUM"
    else:
        status = "BELOW_MINIMUM"

    return {
        "jd_min_experience": jd_min_years,
        "candidate_experience": candidate_years,
        "experience_status": status,
        "candidate_email": get_candidate_email(resume_text),
        "email_needs_confirmation": True,
        "candidate_name": get_candidate_name(resume_text),
        "job_title": get_job_title(jd_text),
    }
