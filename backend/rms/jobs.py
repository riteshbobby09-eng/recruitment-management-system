"""Job openings: each slot holds one active JD that every resume for that job is evaluated against."""
from pathlib import Path

from rms.ingestion.clean import clean_text
from rms.ingestion.extract import extract_text
from rms.ingestion.metadata import get_job_title
from rms.pipeline import jd_document_id


class JobError(ValueError):
    pass


class JDReplaceRequired(JobError):
    """The opening already has a JD; the recruiter must confirm replacing it."""


def set_job_jd(job: dict, jd_bytes: bytes, filename: str, title: str, replace: bool,
               all_jobs: list[dict], jd_folder: Path, now: str) -> dict:
    jd_text = clean_text(extract_text(jd_bytes, filename))["cleaned_text"]
    doc_id = jd_document_id(jd_text)

    # The case key includes the job, but one JD active in two openings would still confuse recruiters.
    for other in all_jobs:
        if other["slot"] != job["slot"] and other["jd"] and other["jd"]["jd_doc_id"] == doc_id:
            raise JobError(f"This JD is already active for job position {other['slot']} ({other['title']}).")

    current = job["jd"]
    if current and current["jd_doc_id"] != doc_id and not replace:
        raise JDReplaceRequired(
            f"Job position {job['slot']} already has an active JD ({current['filename']}). Confirm to replace it."
        )

    suffix = Path(filename).suffix.lower()
    # Same generated name as the evaluation pipeline uses, so a user filename never forms a path.
    (jd_folder / f"{doc_id}{suffix}").write_bytes(jd_bytes)

    if current and current["jd_doc_id"] != doc_id:
        # Candidates evaluated against the old JD keep their records; the JD itself stays listed here.
        job["previous_jds"].append({**current, "replaced_at": now})
    if not current or current["jd_doc_id"] != doc_id:
        job["jd"] = {"jd_doc_id": doc_id, "filename": Path(filename).name, "suffix": suffix, "uploaded_at": now}
    job["title"] = title.strip() or get_job_title(jd_text) or Path(filename).stem
    job["updated_at"] = now
    return job


def clear_job_jd(job: dict, now: str) -> dict:
    """Empty the slot so a new JD can be uploaded. The old JD stays in its history and on disk."""
    if job["jd"]:
        job["previous_jds"].append({**job["jd"], "replaced_at": now})
    job["jd"] = None
    job["title"] = None
    job["updated_at"] = now
    return job


def load_job_jd(job: dict, jd_folder: Path) -> tuple[bytes, str]:
    """The job's active JD file and its original filename."""
    if not job["jd"]:
        raise JobError(f"Upload a JD for job position {job['slot']} first.")
    path = jd_folder / f"{job['jd']['jd_doc_id']}{job['jd']['suffix']}"
    if not path.exists():
        raise JobError(f"The JD file for job position {job['slot']} is missing. Upload it again.")
    return path.read_bytes(), job["jd"]["filename"]


def job_overview(jobs: list[dict], cases: list[dict]) -> list[dict]:
    """Each opening with its JD status and how many candidates were evaluated for it."""
    overview = []
    for job in jobs:
        evaluated = [c for c in cases if c.get("job_id") == job["slot"]]
        current_jd = job["jd"]["jd_doc_id"] if job["jd"] else None
        overview.append({
            **job,
            "status": "ACTIVE" if job["jd"] else "NO_JD",
            "candidates": len(evaluated),
            "candidates_current_jd": sum(1 for c in evaluated if c.get("jd_doc_id") == current_jd),
            "last_evaluated": max((c["updated_at"] for c in evaluated), default=None),
        })
    return overview
