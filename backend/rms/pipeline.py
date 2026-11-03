import hashlib
import logging
from datetime import datetime
from pathlib import Path

from rms.config import Settings
from rms.ingestion.clean import clean_text
from rms.ingestion.extract import extract_text
from rms.ingestion.metadata import build_candidate_metadata
from rms.ingestion.sections import assign_sections, load_section_aliases
from rms.matching.matcher import create_line_chunks, match_requirements
from rms.matching.models import embed_texts
from rms.matching.scoring import build_report
from rms.retrieval.vector_store import EvidenceStore
from rms.workflow.case_repository import CaseRepository
from rms.workflow.lifecycle import INITIAL_STAGE

logger = logging.getLogger(__name__)


class AnalysisError(ValueError):
    pass


def _digest(text: str, length: int) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:length]


def jd_document_id(jd_text: str) -> str:
    """Id of a JD by its cleaned text; the stored file is named after it."""
    return "jd_" + _digest(jd_text, 16)


def analyze_case(
    jd_bytes: bytes, jd_filename: str,
    resume_bytes: bytes, resume_filename: str,
    settings: Settings, store: EvidenceStore, repo: CaseRepository,
    job_id: int | None = None,
) -> dict:
    jd_clean = clean_text(extract_text(jd_bytes, jd_filename))
    resume_clean = clean_text(extract_text(resume_bytes, resume_filename))
    jd_text, resume_text = jd_clean["cleaned_text"], resume_clean["cleaned_text"]

    aliases = load_section_aliases(settings.section_aliases_file)
    jd_chunks = create_line_chunks(assign_sections(jd_clean, aliases), "jd")
    resume_chunks = create_line_chunks(assign_sections(resume_clean, aliases), "resume")
    if not jd_chunks or not resume_chunks:
        raise AnalysisError("The JD and the resume must each contain some text outside section headings.")

    jd_embeddings = embed_texts([c["text"] for c in jd_chunks])
    resume_embeddings = embed_texts([c["text"] for c in resume_chunks])

    matches = match_requirements(jd_chunks, resume_chunks, jd_embeddings, resume_embeddings, settings.similarity_threshold)
    report = build_report(matches, settings.similarity_threshold)

    # Same JD + resume text maps to the same case, so re-uploading keeps interview progress.
    # A job opening is part of the key, so two openings never share a candidate record.
    job_key = f"job:{job_id}\n" if job_id is not None else ""
    case_id = _digest(job_key + jd_text + "\n" + resume_text, 24)
    existing = repo.get(case_id)
    if existing and existing.get("candidature_closed"):
        # A closed candidature is an archived record; re-analysing must not overwrite its evaluation.
        raise AnalysisError("This JD and resume belong to a closed candidature. Its saved record is kept unchanged.")
    jd_doc_id = jd_document_id(jd_text)
    resume_doc_id = "resume_" + _digest(resume_text, 16)
    store.index(jd_chunks, jd_embeddings, document_id=jd_doc_id, candidate_id="shared_jd")
    store.index(resume_chunks, resume_embeddings, document_id=resume_doc_id, candidate_id=resume_doc_id)

    _save_upload(settings.upload_dir / "jd", jd_doc_id, jd_filename, jd_bytes)
    _save_upload(settings.upload_dir / "resumes", resume_doc_id, resume_filename, resume_bytes)

    metadata = build_candidate_metadata(jd_text, resume_text)
    now = datetime.now().astimezone().isoformat()
    case = existing or {
        "id": case_id,
        "created_at": now,
        "candidate_name": None,
        "stage": INITIAL_STAGE,
        "history": [],
        "pending_invite": None,
    }
    case.update({
        "updated_at": now,
        "jd_filename": Path(jd_filename).name,
        "resume_filename": Path(resume_filename).name,
        "jd_doc_id": jd_doc_id,
        "resume_doc_id": resume_doc_id,
        "metadata": metadata,
        "report": report,
        "matches": matches,
        "job_id": job_id,
    })
    # A name the recruiter typed for an invite wins over the one read from the resume.
    case["candidate_name"] = case.get("candidate_name") or metadata["candidate_name"]
    repo.save(case)
    logger.info("Case %s analysed: %s%% semantic coverage", case_id, report["semantic_score"])
    return case


def _save_upload(folder: Path, doc_id: str, filename: str, data: bytes) -> None:
    # Stored under a generated name so user-supplied filenames never form a path.
    (folder / f"{doc_id}{Path(filename).suffix.lower()}").write_bytes(data)
