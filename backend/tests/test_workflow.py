from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from rms.workflow.interview_graph import InterviewWorkflow
from rms.workflow.lifecycle import WorkflowError, record_feedback, validate_invite

TZ = ZoneInfo("Asia/Kolkata")


def _details(**overrides):
    tomorrow = datetime.now(TZ) + timedelta(days=1)
    return {
        "candidate_name": "Asha Rao", "candidate_email": "asha@mail.com",
        "panel_emails": ["lead@corp.com"], "interview_date": tomorrow.strftime("%Y-%m-%d"),
        "interview_time": "11:00", "interview_round": "L1 Technical", "duration_minutes": 45,
        **overrides,
    }


class FakeCalendar:
    def __init__(self, fail_times=0):
        self.sent = []
        self.fail_times = fail_times

    def send_invite(self, details, event_id, tz):
        if self.fail_times:
            self.fail_times -= 1
            raise ConnectionError("network down")
        self.sent.append(event_id)
        return {"event_id": event_id, "meet_link": "https://meet.google.com/x", "calendar_link": None}


@pytest.mark.parametrize("override, message", [
    ({"panel_emails": ["asha@mail.com"]}, "Duplicate"),
    ({"candidate_email": "a@example.com"}, "example.com"),
    ({"duration_minutes": 5}, "Duration"),
    ({"interview_date": "2020-01-01"}, "future"),
    ({"candidate_name": ""}, "Required"),
])
def test_validate_invite_rejects(override, message):
    with pytest.raises(WorkflowError, match=message):
        validate_invite(_details(**override), TZ)


def test_feedback_state_machine():
    case = {"stage": "L1_SCHEDULED", "history": []}
    assert record_feedback(case, "PASS", "strong BGP", TZ) == "READY_L2"
    with pytest.raises(WorkflowError):
        record_feedback(case, "PASS", "again", TZ)
    case["stage"] = "HR_SCHEDULED"
    with pytest.raises(WorkflowError, match="mandatory"):
        record_feedback(case, "SELECT", "  ", TZ)
    assert record_feedback(case, "SELECT", "offer", TZ) == "CLOSED_SELECTED"


def test_invite_needs_approval_and_survives_restart(tmp_path):
    calendar = FakeCalendar()
    db = tmp_path / "checkpoints.sqlite3"
    InterviewWorkflow(db, calendar, TZ).start("t1", _details(), "evt1")
    assert calendar.sent == []

    # A new instance (as after a backend restart) resumes the same paused approval.
    result = InterviewWorkflow(db, calendar, TZ).decide("t1", approved=True)
    assert result["event_id"] == "evt1"
    assert calendar.sent == ["evt1"]


def test_cancel_sends_nothing(tmp_path):
    calendar = FakeCalendar()
    workflow = InterviewWorkflow(tmp_path / "c.sqlite3", calendar, TZ)
    workflow.start("t2", _details(), "evt2")
    assert workflow.decide("t2", approved=False) is None
    assert calendar.sent == []


def test_failed_send_can_be_retried(tmp_path):
    calendar = FakeCalendar(fail_times=1)
    workflow = InterviewWorkflow(tmp_path / "c.sqlite3", calendar, TZ)
    workflow.start("t3", _details(), "evt3")
    with pytest.raises(ConnectionError):
        workflow.decide("t3", approved=True)
    assert workflow.decide("t3", approved=True)["event_id"] == "evt3"
    assert calendar.sent == ["evt3"]
