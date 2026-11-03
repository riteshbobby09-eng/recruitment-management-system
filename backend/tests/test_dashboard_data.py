from datetime import date

import pytest

from rms.analytics import build_analytics, ensure_report_fields
from rms.ingestion.metadata import get_candidate_name, get_job_title
from rms.matching.scoring import build_report, suitability


@pytest.mark.parametrize("text, expected", [
    ("Priya Nair\npriya@mail.com\nSummary", "Priya Nair"),
    ("RESUME\nRahul K. Verma\n+91 98765 43210", "Rahul K. Verma"),
    ("Name: Anjali Rao\nEmail: a@b.co", "Anjali Rao"),
    ("Senior Network Engineer\nSummary", None),
    ("priya@mail.com\n+91 98765 43210", None),
])
def test_candidate_name(text, expected):
    assert get_candidate_name(text) == expected


@pytest.mark.parametrize("text, expected", [
    ("Senior Network Engineer\nJob Summary\nWe are hiring.", "Senior Network Engineer"),
    ("Job Description\nPosition: Data Scientist\nAbout us", "Data Scientist"),
    ("We are a fast growing company building payments infrastructure for India.", None),
])
def test_job_title(text, expected):
    assert get_job_title(text) == expected


def test_suitability_bands():
    assert [suitability(s) for s in (100, 75, 74.9, 60, 40, 39.9, 0)] == [
        "STRONG", "STRONG", "GOOD", "GOOD", "PARTIAL", "WEAK", "WEAK"
    ]


def _match(jd_line, section, score, resume_line=1, threshold=0.70):
    return {
        "jd_line": jd_line, "jd_text": f"requirement {jd_line}", "jd_section": section, "jd_scoring_section": section,
        "resume_line": resume_line, "resume_text": f"evidence {resume_line}", "resume_section": "skills",
        "resume_scoring_section": "skills", "similarity_score": score, "semantic_match": score >= threshold,
        "reuse_count": 1 if score >= threshold else 0,
    }


def _matches():
    return [
        _match(1, "skills", 0.91), _match(2, "skills", 0.55, 2),
        _match(3, "work_experience", 0.80, 3), _match(4, "other", 0.62, 4),
    ]


def test_named_scores_agree_with_sections_and_missing_lines():
    report = build_report(_matches(), 0.70)
    assert report["scores"] == {"overall": 50.0, "skills": 50.0, "experience": 100.0, "education": None}
    assert report["suitability"] == "PARTIAL"
    # Weakest first, each with its closest resume line as evidence.
    assert [(m["jd_line"], m["closest_resume_line"]) for m in report["missing_requirements"]] == [(2, 2), (4, 4)]


def _case(case_id, created, stage="READY_L1", rounds=(), job_title="Network Engineer"):
    matches = _matches()
    return {
        "id": case_id, "created_at": created, "updated_at": created, "jd_filename": "jd.docx",
        "resume_filename": f"{case_id}.docx", "candidate_name": None, "stage": stage, "jd_doc_id": "jd_1",
        "pending_invite": None,
        "history": [{"type": "invite", "round": r} for r in rounds],
        "metadata": {"candidate_email": None, "experience_status": "MEETS_MINIMUM",
                     "candidate_name": case_id.title(), "job_title": job_title},
        "report": build_report(matches, 0.70),
        "matches": matches,
    }


def test_analytics_counts_funnel_and_trend():
    cases = [
        _case("asha", "2026-11-03T10:00:00+05:30", stage="L2_SCHEDULED", rounds=("L1 Technical", "L2 Technical")),
        _case("bilal", "2026-11-02T10:00:00+05:30", stage="CLOSED_REJECTED", rounds=("L1 Technical",)),
        _case("chen", "2026-09-01T10:00:00+05:30"),
    ]
    result = build_analytics(cases, date(2026, 11, 3), days=30)

    assert result["kpis"]["evaluations"] == 3
    assert result["kpis"]["avg_score"] == 50.0
    assert result["kpis"]["in_interviews"] == 1
    assert result["kpis"]["rejected"] == 1
    assert result["kpis"]["closed_candidatures"] == 0
    assert result["suitability"] == {"STRONG": 0, "GOOD": 0, "PARTIAL": 3, "WEAK": 0}
    assert [(c["to"], c["count"], c["rate"]) for c in result["conversion"]] == [
        ("L1 Technical", 2, 66.7), ("L2 Technical", 1, 50.0), ("HR Discussion", 0, 0.0), ("Selected", 0, None),
    ]
    assert result["top_missing"][0] == {"requirement": "requirement 2", "candidates": 3, "share": 100.0}
    assert result["jobs"] == [{"job_title": "Network Engineer", "candidates": 3, "avg_score": 50.0, "best_score": 50.0}]
    # The September case is outside the 30-day window.
    assert sum(p["evaluations"] for p in result["trend"]["points"]) == 2
    assert result["trend"]["points"][-1] == {
        "date": "2026-11-03", "evaluations": 1, "avg_score": 50.0, "round1": 0, "round2": 0, "hr": 0, "selected": 0,
    }
    assert [r["candidate_name"] for r in result["recent"]] == ["Asha", "Bilal", "Chen"]


def test_trend_counts_candidates_moving_into_interview_rounds():
    case = _case("asha", "2026-11-01T10:00:00+05:30", stage="CLOSED_SELECTED")
    case["history"] = [
        {"type": "invite", "round": "L1 Technical", "at": "2026-11-01T12:00:00+05:30"},
        {"type": "invite", "round": "L2 Technical", "at": "2026-11-02T12:00:00+05:30"},
        {"type": "invite", "round": "HR Discussion", "at": "2026-11-03T09:00:00+05:30"},
        {"type": "feedback", "decision": "SELECT", "at": "2026-11-03T17:00:00+05:30"},
        {"type": "invite_cancelled", "round": "L1 Technical", "at": "2026-11-01T11:00:00+05:30"},
    ]
    points = {p["date"]: p for p in build_analytics([case], date(2026, 11, 3), days=7)["trend"]["points"]}
    assert (points["2026-11-01"]["evaluations"], points["2026-11-01"]["round1"]) == (1, 1)
    assert points["2026-11-02"]["round2"] == 1
    assert (points["2026-11-03"]["hr"], points["2026-11-03"]["selected"]) == (1, 1)
    assert sum(p["round1"] for p in points.values()) == 1  # a cancelled draft is not a move into a round


def test_old_cases_gain_new_fields():
    case = _case("dev", "2026-11-03T10:00:00+05:30")
    for key in ("scores", "suitability", "missing_requirements"):
        del case["report"][key]
    ensure_report_fields(case)
    assert case["report"]["scores"]["overall"] == 50.0
    assert len(case["report"]["missing_requirements"]) == 2
    assert case["candidate_name"] == "Dev"
