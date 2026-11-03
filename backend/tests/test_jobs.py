import io

import numpy as np
import pytest
from docx import Document

from rms import pipeline
from rms.config import Settings
from rms.jobs import JDReplaceRequired, JobError, clear_job_jd, job_overview, load_job_jd, set_job_jd
from rms.workflow.case_repository import CaseRepository
from rms.workflow.job_repository import JobRepository

NOW = "2026-11-03T10:00:00+05:30"


def _docx(*lines: str) -> bytes:
    document = Document()
    for line in lines:
        document.add_paragraph(line)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


NETWORK_JD = _docx("Senior Network Engineer", "Skills", "BGP and OSPF routing", "Cisco and Juniper switches")
DATA_JD = _docx("Data Scientist", "Skills", "Python and scikit-learn", "SQL and data warehousing")
RESUME = _docx("Asha Rao", "asha@mail.com", "Skills", "BGP, OSPF, EIGRP", "Python scripting")


@pytest.fixture
def jobs(tmp_path):
    return JobRepository(tmp_path / "rms.sqlite3")


def test_four_empty_slots_are_created_once(tmp_path, jobs):
    assert [(j["slot"], j["jd"]) for j in jobs.list()] == [(1, None), (2, None), (3, None), (4, None)]
    JobRepository(tmp_path / "rms.sqlite3")  # a restart must not duplicate or reset slots
    assert len(jobs.list()) == 4


def test_upload_sets_title_and_stores_the_file(tmp_path, jobs):
    job = set_job_jd(jobs.get(1), NETWORK_JD, "network.docx", "", False, jobs.list(), tmp_path, NOW)
    jobs.save(job)

    saved = jobs.get(1)
    assert saved["title"] == "Senior Network Engineer"
    assert saved["jd"]["filename"] == "network.docx"
    assert load_job_jd(saved, tmp_path) == (NETWORK_JD, "network.docx")


def test_replacing_needs_confirmation_and_keeps_the_old_jd(tmp_path, jobs):
    jobs.save(set_job_jd(jobs.get(1), NETWORK_JD, "network.docx", "", False, jobs.list(), tmp_path, NOW))

    with pytest.raises(JDReplaceRequired):
        set_job_jd(jobs.get(1), DATA_JD, "ds.docx", "", False, jobs.list(), tmp_path, NOW)

    job = set_job_jd(jobs.get(1), DATA_JD, "ds.docx", "Lead Data Scientist", True, jobs.list(), tmp_path, NOW)
    assert job["title"] == "Lead Data Scientist"
    assert job["jd"]["filename"] == "ds.docx"
    assert [p["filename"] for p in job["previous_jds"]] == ["network.docx"]


def test_reuploading_the_same_jd_is_not_a_replacement(tmp_path, jobs):
    jobs.save(set_job_jd(jobs.get(1), NETWORK_JD, "network.docx", "", False, jobs.list(), tmp_path, NOW))
    job = set_job_jd(jobs.get(1), NETWORK_JD, "network_copy.docx", "", False, jobs.list(), tmp_path, NOW)
    assert job["previous_jds"] == []


def test_one_jd_cannot_be_active_in_two_openings(tmp_path, jobs):
    jobs.save(set_job_jd(jobs.get(1), NETWORK_JD, "network.docx", "", False, jobs.list(), tmp_path, NOW))
    with pytest.raises(JobError, match="already active for job position 1"):
        set_job_jd(jobs.get(2), NETWORK_JD, "network.docx", "", False, jobs.list(), tmp_path, NOW)


def test_clearing_empties_the_slot_and_keeps_history(tmp_path, jobs):
    jobs.save(set_job_jd(jobs.get(1), NETWORK_JD, "network.docx", "", False, jobs.list(), tmp_path, NOW))
    jobs.save(clear_job_jd(jobs.get(1), NOW))

    job = jobs.get(1)
    assert (job["jd"], job["title"]) == (None, None)
    assert [p["filename"] for p in job["previous_jds"]] == ["network.docx"]
    # The cleared slot accepts a fresh JD without a replace confirmation.
    job = set_job_jd(job, DATA_JD, "ds.docx", "", False, jobs.list(), tmp_path, NOW)
    assert job["title"] == "Data Scientist"


def test_evaluating_needs_a_jd(tmp_path, jobs):
    with pytest.raises(JobError, match="Upload a JD"):
        load_job_jd(jobs.get(3), tmp_path)


class _NoStore:
    def index(self, *args, **kwargs):
        return 0


def _fake_embed(texts):
    # Stand-in for BGE: deterministic unit vectors, so this test needs no model download.
    rng = np.random.default_rng(len(texts))
    vectors = rng.normal(size=(len(texts), 8))
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def test_same_resume_for_two_jobs_gives_two_separate_records(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "embed_texts", _fake_embed)
    settings = Settings(data_dir=tmp_path)
    for folder in ("jd", "resumes"):
        (settings.upload_dir / folder).mkdir(parents=True)
    repo = CaseRepository(tmp_path / "rms.sqlite3")

    first = pipeline.analyze_case(NETWORK_JD, "jd.docx", RESUME, "cv.docx", settings, _NoStore(), repo, job_id=1)
    second = pipeline.analyze_case(NETWORK_JD, "jd.docx", RESUME, "cv.docx", settings, _NoStore(), repo, job_id=2)
    again = pipeline.analyze_case(NETWORK_JD, "jd.docx", RESUME, "cv.docx", settings, _NoStore(), repo, job_id=1)

    assert first["id"] != second["id"]
    assert (first["job_id"], second["job_id"]) == (1, 2)
    assert again["id"] == first["id"]  # re-evaluating within one job updates its own record
    assert len(repo.list_all()) == 2


def test_overview_counts_candidates_per_opening(tmp_path, jobs):
    jobs.save(set_job_jd(jobs.get(2), DATA_JD, "ds.docx", "", False, jobs.list(), tmp_path, NOW))
    current = jobs.get(2)["jd"]["jd_doc_id"]
    cases = [
        {"job_id": 2, "jd_doc_id": current, "updated_at": "2026-11-03T09:00:00+05:30"},
        {"job_id": 2, "jd_doc_id": "jd_old", "updated_at": "2026-11-02T09:00:00+05:30"},
        {"job_id": 1, "jd_doc_id": "jd_x", "updated_at": "2026-11-03T11:00:00+05:30"},
        {"jd_doc_id": "jd_y", "updated_at": "2026-11-01T09:00:00+05:30"},
    ]
    overview = {j["slot"]: j for j in job_overview(jobs.list(), cases)}
    assert overview[2]["status"] == "ACTIVE" and overview[1]["status"] == "NO_JD"
    assert (overview[2]["candidates"], overview[2]["candidates_current_jd"]) == (2, 1)
    assert overview[2]["last_evaluated"] == "2026-11-03T09:00:00+05:30"
    assert overview[4]["candidates"] == 0
