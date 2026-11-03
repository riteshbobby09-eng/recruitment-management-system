import re
from datetime import datetime
from zoneinfo import ZoneInfo

ROUND_FOR_STAGE = {"READY_L1": "L1 Technical", "READY_L2": "L2 Technical", "READY_HR": "HR Discussion"}
SENT_STAGES = {"READY_L1": "L1_SCHEDULED", "READY_L2": "L2_SCHEDULED", "READY_HR": "HR_SCHEDULED"}
FEEDBACK_TRANSITIONS = {
    "L1_SCHEDULED": {"PASS": "READY_L2", "REJECT": "CLOSED_REJECTED"},
    "L2_SCHEDULED": {"PASS": "READY_HR", "REJECT": "CLOSED_REJECTED"},
    "HR_SCHEDULED": {"SELECT": "CLOSED_SELECTED", "REJECT": "CLOSED_REJECTED"},
}
INITIAL_STAGE = "READY_L1"

REQUIRED_INVITE_FIELDS = (
    "candidate_name", "candidate_email", "panel_emails",
    "interview_date", "interview_time", "interview_round", "duration_minutes",
)


class WorkflowError(ValueError):
    pass


def interview_start(details: dict, tz: ZoneInfo) -> datetime:
    return datetime.strptime(f"{details['interview_date']} {details['interview_time']}", "%Y-%m-%d %H:%M").replace(tzinfo=tz)


def validate_invite(data: dict, tz: ZoneInfo) -> dict:
    missing = [k for k in REQUIRED_INVITE_FIELDS if data.get(k) in (None, "", [])]
    if missing:
        raise WorkflowError("Required fields: " + ", ".join(missing))

    d = dict(data)
    d["candidate_name"] = d["candidate_name"].strip()
    d["candidate_email"] = d["candidate_email"].strip()
    d["panel_emails"] = [e.strip() for e in d["panel_emails"] if e.strip()]
    if not d["candidate_name"] or not d["panel_emails"]:
        raise WorkflowError("Candidate name and at least one panel email are required.")

    emails = [d["candidate_email"], *d["panel_emails"]]
    if len(emails) != len({e.lower() for e in emails}):
        raise WorkflowError("Duplicate candidate/panel email address.")
    if any(not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", e) for e in emails):
        raise WorkflowError("Invalid candidate or panel email address.")
    if any(e.lower().endswith("@example.com") for e in emails):
        raise WorkflowError("Use actual authorized test addresses, not example.com.")

    d["duration_minutes"] = int(d["duration_minutes"])
    if not 15 <= d["duration_minutes"] <= 180:
        raise WorkflowError("Duration must be between 15 and 180 minutes.")
    try:
        start = interview_start(d, tz)
    except ValueError as exc:
        raise WorkflowError("Interview date must be YYYY-MM-DD and time HH:MM.") from exc
    if start <= datetime.now(tz):
        raise WorkflowError(f"Select a future interview date/time ({tz.key}).")
    return d


FINAL_DECISIONS = {"CLOSED_SELECTED": "SELECTED", "CLOSED_REJECTED": "REJECTED"}


def close_candidature(case: dict, note: str, tz: ZoneInfo) -> dict:
    """Archive a decided candidature. Nothing is deleted: the case keeps its evaluation and history,
    and the closure record adds a snapshot of the final result."""
    if case.get("candidature_closed"):
        raise WorkflowError("This candidature is already closed.")
    if case["stage"] not in FINAL_DECISIONS:
        raise WorkflowError("Record the final decision (Selected or Rejected) before closing the candidature.")
    report = case["report"]
    closure = {
        "at": datetime.now(tz).isoformat(),
        "final_decision": FINAL_DECISIONS[case["stage"]],
        "note": note.strip(),
        "interviews": sum(1 for h in case["history"] if h["type"] == "invite"),
        "evaluation": {
            "overall": report["semantic_score"],
            "scores": report.get("scores"),
            "suitability": report.get("suitability"),
            "matched_jd": report["matched_jd"],
            "total_jd": report["total_jd"],
        },
    }
    case["candidature_closed"] = closure
    case["history"].append({"type": "candidature_closed", "decision": closure["final_decision"], "note": closure["note"], "at": closure["at"]})
    return closure


def record_feedback(case: dict, decision: str, note: str, tz: ZoneInfo) -> str:
    """Only recruiter-supplied round feedback advances the candidature."""
    stage = case["stage"]
    if decision not in FEEDBACK_TRANSITIONS.get(stage, {}):
        raise WorkflowError(f"Feedback '{decision}' is not valid at stage {stage}.")
    if not note.strip():
        raise WorkflowError("Recruiter feedback is mandatory.")
    case["history"].append({
        "type": "feedback", "stage": stage, "decision": decision,
        "note": note.strip(), "at": datetime.now(tz).isoformat(),
    })
    case["stage"] = FEEDBACK_TRANSITIONS[stage][decision]
    return case["stage"]
