"""Recruitment analytics for the dashboard, computed from stored cases (no sampled or estimated values)."""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from rms.matching.scoring import SUITABILITY_BANDS, missing_requirements, summarize_scores
from rms.workflow.case_repository import summarize_case
from rms.workflow.lifecycle import ROUND_FOR_STAGE

INTERVIEW_STAGES = ("L1_SCHEDULED", "READY_L2", "L2_SCHEDULED", "READY_HR", "HR_SCHEDULED")
ROUNDS = tuple(ROUND_FOR_STAGE.values())  # L1 Technical, L2 Technical, HR Discussion
# Interview round (as stored in invite history) -> trend series name.
TREND_ROUNDS = {"L1 Technical": "round1", "L2 Technical": "round2", "HR Discussion": "hr"}
RECENT_COUNT = 5
TOP_MISSING_COUNT = 5


def ensure_report_fields(case: dict) -> dict:
    """Add fields newer than the stored case, so old cases render like new ones."""
    report = case["report"]
    if "scores" not in report:
        report.update(summarize_scores(report))
    if "missing_requirements" not in report:
        report["missing_requirements"] = missing_requirements(case["matches"])
    case["candidate_name"] = case.get("candidate_name") or case["metadata"].get("candidate_name")
    return case


def _average(values: list[float | None]) -> float | None:
    present = [v for v in values if v is not None]
    return round(sum(present) / len(present), 2) if present else None


def _rate(part: int, whole: int) -> float | None:
    return round(100 * part / whole, 1) if whole else None


def _rounds_invited(case: dict) -> set[str]:
    return {h["round"] for h in case["history"] if h["type"] == "invite"}


def build_analytics(cases: list[dict], today: date, days: int = 30) -> dict:
    summaries = [summarize_case(c) for c in cases]
    total = len(summaries)

    stages = Counter(s["stage"] for s in summaries)
    suitability = Counter(s["suitability"] for s in summaries)

    # Funnel: how many cases reached each interview round, and how many of those moved on.
    invited = [_rounds_invited(c) for c in cases]
    reached = [total] + [sum(r in rounds for rounds in invited) for r in ROUNDS] + [stages["CLOSED_SELECTED"]]
    steps = ["Evaluated", *ROUNDS, "Selected"]
    conversion = [
        {"from": steps[i], "to": steps[i + 1], "count": reached[i + 1], "rate": _rate(reached[i + 1], reached[i])}
        for i in range(len(steps) - 1)
    ]

    by_job: dict[str, list[dict]] = defaultdict(list)
    for s in summaries:
        by_job[s["job_title"] or s["jd_filename"]].append(s)
    jobs = sorted(
        (
            {
                "job_title": title,
                "candidates": len(items),
                "avg_score": _average([i["semantic_score"] for i in items]),
                "best_score": max(i["semantic_score"] for i in items),
            }
            for title, items in by_job.items()
        ),
        key=lambda j: j["candidates"],
        reverse=True,
    )

    # Missing requirements: how many evaluated candidates lacked each JD line (same text counted once per case).
    missing = Counter()
    for case in cases:
        missing.update({m["jd_text"] for m in missing_requirements(case["matches"])})
    # Ties sorted by text, so the list does not depend on set iteration order.
    ranked = sorted(missing.items(), key=lambda item: (-item[1], item[0]))[:TOP_MISSING_COUNT]
    top_missing = [{"requirement": text, "candidates": count, "share": _rate(count, total)} for text, count in ranked]

    start = today - timedelta(days=days - 1)
    per_day: dict[date, list[float]] = {start + timedelta(days=i): [] for i in range(days)}
    for s in summaries:
        created = datetime.fromisoformat(s["created_at"]).date()
        if created in per_day:
            per_day[created].append(s["semantic_score"])
    # Candidates moving into each interview round per day: invites sent, plus final selections.
    progress: dict[date, Counter] = defaultdict(Counter)
    for case in cases:
        for h in case["history"]:
            if not h.get("at"):
                continue
            if h["type"] == "invite" and h.get("round") in TREND_ROUNDS:
                progress[datetime.fromisoformat(h["at"]).date()][TREND_ROUNDS[h["round"]]] += 1
            elif h["type"] == "feedback" and h.get("decision") == "SELECT":
                progress[datetime.fromisoformat(h["at"]).date()]["selected"] += 1
    trend = [
        {
            "date": day.isoformat(), "evaluations": len(scores), "avg_score": _average(scores),
            **{key: progress[day][key] for key in (*TREND_ROUNDS.values(), "selected")},
        }
        for day, scores in per_day.items()
    ]

    return {
        "kpis": {
            "evaluations": total,
            "avg_score": _average([s["semantic_score"] for s in summaries]),
            "avg_skills": _average([s["scores"]["skills"] for s in summaries]),
            "avg_experience": _average([s["scores"]["experience"] for s in summaries]),
            "avg_education": _average([s["scores"]["education"] for s in summaries]),
            "strong_matches": suitability["STRONG"],
            "in_interviews": sum(stages[st] for st in INTERVIEW_STAGES),
            "selected": stages["CLOSED_SELECTED"],
            "rejected": stages["CLOSED_REJECTED"],
            "awaiting_approval": sum(1 for c in cases if c.get("pending_invite")),
            "closed_candidatures": sum(1 for c in cases if c.get("candidature_closed")),
            "jobs": len(by_job),
        },
        "stages": dict(stages),
        "suitability": {band: suitability[band] for band, _ in SUITABILITY_BANDS},
        "conversion": conversion,
        "jobs": jobs,
        "top_missing": top_missing,
        "trend": {"days": days, "points": trend},
        "recent": summaries[:RECENT_COUNT],
    }
