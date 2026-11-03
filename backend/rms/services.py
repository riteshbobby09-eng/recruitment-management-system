import threading
from functools import lru_cache
from zoneinfo import ZoneInfo

from rms.config import get_settings
from rms.llm.providers import FallbackLLM, build_llm
from rms.retrieval.qa import RecruiterQA
from rms.retrieval.vector_store import EvidenceStore
from rms.workflow.calendar import GoogleCalendar
from rms.workflow.case_repository import CaseRepository
from rms.workflow.interview_graph import InterviewWorkflow
from rms.workflow.job_repository import JobRepository

# Serialises read-modify-write updates of a case across concurrent requests.
case_lock = threading.Lock()


@lru_cache(maxsize=1)
def timezone() -> ZoneInfo:
    return ZoneInfo(get_settings().timezone)


@lru_cache(maxsize=1)
def repository() -> CaseRepository:
    return CaseRepository(get_settings().db_path)


@lru_cache(maxsize=1)
def job_repository() -> JobRepository:
    return JobRepository(get_settings().db_path)


@lru_cache(maxsize=1)
def evidence_store() -> EvidenceStore:
    return EvidenceStore(path=get_settings().qdrant_path)


@lru_cache(maxsize=1)
def calendar() -> GoogleCalendar:
    return GoogleCalendar(get_settings())


@lru_cache(maxsize=1)
def interview_workflow() -> InterviewWorkflow:
    return InterviewWorkflow(get_settings().checkpoint_db_path, calendar(), timezone())


_llm: FallbackLLM | None = None
_llm_lock = threading.Lock()


def llm() -> FallbackLLM:
    # Not lru_cached: a missing key raises, and the next call should retry after the key is added.
    global _llm
    with _llm_lock:
        if _llm is None:
            _llm = build_llm(get_settings())
        return _llm


def reset_llm() -> None:
    global _llm
    with _llm_lock:
        _llm = None


def recruiter_qa() -> RecruiterQA:
    return RecruiterQA(evidence_store(), llm())
