import copy
from zoneinfo import ZoneInfo

import pytest

from rms.workflow.case_repository import CaseRepository
from rms.workflow.lifecycle import WorkflowError, close_candidature

TZ = ZoneInfo("Asia/Kolkata")


def _case(stage):
    return {
        "id": "case1", "created_at": "2026-11-01T10:00:00+05:30", "updated_at": "2026-11-01T10:00:00+05:30",
        "jd_filename": "jd.docx", "resume_filename": "cv.docx", "candidate_name": "Asha Rao", "stage": stage,
        "pending_invite": None, "jd_doc_id": "jd_1",
        "history": [
            {"type": "invite", "round": "L1 Technical"},
            {"type": "feedback", "stage": "L1_SCHEDULED", "decision": "PASS", "note": "Strong"},
            {"type": "invite", "round": "HR Discussion"},
            {"type": "feedback", "stage": "HR_SCHEDULED", "decision": "SELECT", "note": "Offer"},
        ],
        "metadata": {"candidate_email": "asha@mail.com", "experience_status": "MEETS_MINIMUM"},
        "report": {"semantic_score": 80.0, "matched_jd": 8, "total_jd": 10, "sections": [],
                   "scores": {"overall": 80.0, "skills": 75.0, "experience": 100.0, "education": None},
                   "suitability": "STRONG"},
        "matches": [{"jd_line": 1}],
    }


@pytest.mark.parametrize("stage", ["READY_L1", "L2_SCHEDULED", "HR_SCHEDULED"])
def test_close_needs_a_final_decision(stage):
    with pytest.raises(WorkflowError, match="final decision"):
        close_candidature(_case(stage), "", TZ)


def test_close_keeps_everything_and_snapshots_the_result():
    case = _case("CLOSED_SELECTED")
    before = copy.deepcopy(case)

    closure = close_candidature(case, "  Joined on 1 Dec  ", TZ)

    assert closure["final_decision"] == "SELECTED"
    assert closure["note"] == "Joined on 1 Dec"
    assert closure["interviews"] == 2
    assert closure["evaluation"]["overall"] == 80.0
    assert closure["evaluation"]["suitability"] == "STRONG"
    # Evaluation, matches and earlier history are untouched; one closing entry is added.
    assert case["report"] == before["report"] and case["matches"] == before["matches"]
    assert case["history"][:-1] == before["history"]
    assert case["history"][-1]["type"] == "candidature_closed"
    assert case["stage"] == "CLOSED_SELECTED"


def test_close_twice_is_rejected():
    case = _case("CLOSED_REJECTED")
    close_candidature(case, "", TZ)
    with pytest.raises(WorkflowError, match="already closed"):
        close_candidature(case, "", TZ)


def test_closed_record_persists_in_the_database(tmp_path):
    repo = CaseRepository(tmp_path / "rms.sqlite3")
    case = _case("CLOSED_REJECTED")
    close_candidature(case, "Not a fit", TZ)
    repo.save(case)

    # A new repository instance reads the same file, as after an application restart.
    reloaded = CaseRepository(tmp_path / "rms.sqlite3").get("case1")
    assert reloaded["candidature_closed"]["final_decision"] == "REJECTED"
    assert len(reloaded["history"]) == 5
    assert reloaded["report"]["semantic_score"] == 80.0
