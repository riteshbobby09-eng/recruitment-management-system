import logging
import threading
from contextlib import asynccontextmanager
from datetime import datetime
from urllib.parse import quote
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse

from rms import services
from rms.analytics import build_analytics, ensure_report_fields
from rms.api.schemas import (
    CloseCandidatureRequest, FeedbackRequest, InviteDecisionRequest, InviteDraftRequest, LLMKeyRequest, QuestionRequest,
)
from rms.config import get_settings, update_env_file
from rms.ingestion.extract import SUPPORTED_EXTENSIONS, ExtractionError
from rms.jobs import JDReplaceRequired, JobError, job_overview, load_job_jd, set_job_jd
from rms.llm.providers import PROVIDER_ORDER, LLMNotConfiguredError, LLMUnavailableError, llm_key_present
from rms.matching import models
from rms.pipeline import AnalysisError, analyze_case
from rms.workflow.calendar import CalendarNotConnectedError
from rms.workflow.case_repository import summarize_case
from rms.workflow.lifecycle import (
    ROUND_FOR_STAGE, SENT_STAGES, WorkflowError, close_candidature, record_feedback, validate_invite,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
for noisy in ("httpx", "httpx2", "huggingface_hub", "sentence_transformers"):
    logging.getLogger(noisy).setLevel(logging.WARNING)
logger = logging.getLogger("rms")


@asynccontextmanager
async def lifespan(_: FastAPI):
    services.repository()
    services.job_repository()
    # The first run downloads ~550 MB of model weights; load them without blocking startup.
    threading.Thread(target=models.warm_up, name="model-warmup", daemon=True).start()
    yield


app = FastAPI(title="Recruitment Management System API", version="0.1.0", lifespan=lifespan)
settings = get_settings()
app.add_middleware(
    CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"]
)


def _error(status: int, message: str):
    return JSONResponse(status_code=status, content={"detail": message})


@app.exception_handler(WorkflowError)
@app.exception_handler(ExtractionError)
@app.exception_handler(AnalysisError)
@app.exception_handler(JobError)
async def _bad_request(_: Request, exc: Exception):
    return _error(400, str(exc))


@app.exception_handler(CalendarNotConnectedError)
@app.exception_handler(LLMNotConfiguredError)
@app.exception_handler(JDReplaceRequired)
async def _not_configured(_: Request, exc: Exception):
    return _error(409, str(exc))


@app.exception_handler(LLMUnavailableError)
async def _upstream(_: Request, exc: Exception):
    return _error(502, str(exc))


def _get_case(case_id: str) -> dict:
    case = services.repository().get(case_id)
    if case is None:
        raise HTTPException(404, "Case not found.")
    return ensure_report_fields(case)


def _touch(case: dict) -> None:
    case["updated_at"] = datetime.now().astimezone().isoformat()
    services.repository().save(case)


# ---------- health & settings ----------

@app.get("/api/health")
def health():
    return {"status": "ok", "models_loaded": models.models_loaded()}


@app.get("/api/settings")
def settings_status():
    return {
        "models_loaded": models.models_loaded(),
        "embedding_model": settings.embedding_model,
        "reranker_model": settings.reranker_model,
        "similarity_threshold": settings.similarity_threshold,
        "timezone": settings.timezone,
        "llm": {
            "provider": settings.llm_provider,
            "key_present": llm_key_present(settings),
            "ui_key_entry": settings.allow_ui_key_entry,
            "fallbacks": [
                {"provider": name, "key_present": llm_key_present(settings, name)}
                for name in PROVIDER_ORDER if name != settings.llm_provider.lower()
            ],
        },
        "calendar": services.calendar().status(),
    }


@app.post("/api/settings/llm")
def save_llm_key(body: LLMKeyRequest):
    if not settings.allow_ui_key_entry:
        raise HTTPException(403, "Key entry from the UI is disabled; configure keys in the server environment.")
    key_field = f"{body.provider}_api_key"
    update_env_file({"LLM_PROVIDER": body.provider, key_field.upper(): body.api_key})
    settings.llm_provider = body.provider
    setattr(settings, key_field, body.api_key)
    services.reset_llm()
    logger.info("LLM provider set to %s from the Settings page", body.provider)
    return settings_status()


@app.post("/api/settings/llm/test")
def test_llm():
    result = services.llm().complete("Reply with exactly one word: OK")
    return {"ok": True, "provider": result.provider, "model": result.model, "seconds": result.seconds, "reply": result.text[:100]}


# ---------- cases ----------

def _read_upload(upload: UploadFile, label: str) -> bytes:
    name = upload.filename or ""
    if not name.lower().endswith(SUPPORTED_EXTENSIONS):
        raise HTTPException(400, f"{label} must be a PDF or DOCX file.")
    limit = settings.max_upload_mb * 1024 * 1024
    data = upload.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"{label} is larger than {settings.max_upload_mb} MB.")
    return data


@app.post("/api/cases")
def create_case(jd: UploadFile = File(...), resume: UploadFile = File(...)):
    jd_bytes = _read_upload(jd, "Job description")
    resume_bytes = _read_upload(resume, "Resume")
    with services.case_lock:
        return analyze_case(
            jd_bytes, jd.filename, resume_bytes, resume.filename,
            settings, services.evidence_store(), services.repository(),
        )


def _cases_for(job_id: int | None) -> list[dict]:
    cases = services.repository().list_all()
    return cases if job_id is None else [c for c in cases if c.get("job_id") == job_id]


@app.get("/api/cases")
def list_cases(job_id: int | None = Query(None, ge=1, le=4)):
    return [summarize_case(c) for c in _cases_for(job_id)]


@app.get("/api/analytics")
def analytics(days: int = Query(30, ge=7, le=365), job_id: int | None = Query(None, ge=1, le=4)):
    return build_analytics(_cases_for(job_id), datetime.now(services.timezone()).date(), days)


# ---------- job openings ----------

def _get_job(slot: int) -> dict:
    job = services.job_repository().get(slot)
    if job is None:
        raise HTTPException(404, "Job position not found.")
    return job


@app.get("/api/jobs")
def list_jobs():
    return job_overview(services.job_repository().list(), services.repository().list_all())


@app.put("/api/jobs/{slot}/jd")
def upload_job_jd(slot: int, jd: UploadFile = File(...), title: str = Form("", max_length=120), replace: bool = Form(False)):
    """Set the job's JD. Replacing an existing JD needs `replace=true`, i.e. the recruiter's confirmation."""
    jd_bytes = _read_upload(jd, "Job description")
    with services.case_lock:
        job = _get_job(slot)
        set_job_jd(
            job, jd_bytes, jd.filename, title, replace, services.job_repository().list(),
            settings.upload_dir / "jd", datetime.now().astimezone().isoformat(),
        )
        services.job_repository().save(job)
    logger.info("Job opening %s JD set: %s", slot, job["jd"]["filename"])
    return next(j for j in list_jobs() if j["slot"] == slot)


@app.post("/api/jobs/{slot}/cases")
def evaluate_for_job(slot: int, resume: UploadFile = File(...)):
    """Evaluate one resume against the job opening's active JD."""
    resume_bytes = _read_upload(resume, "Resume")
    job = _get_job(slot)
    jd_bytes, jd_filename = load_job_jd(job, settings.upload_dir / "jd")
    with services.case_lock:
        return analyze_case(
            jd_bytes, jd_filename, resume_bytes, resume.filename,
            settings, services.evidence_store(), services.repository(), job_id=slot,
        )


@app.get("/api/cases/{case_id}")
def get_case(case_id: str):
    return _get_case(case_id)


@app.post("/api/cases/{case_id}/qa")
def ask_question(case_id: str, body: QuestionRequest):
    case = _get_case(case_id)
    return services.recruiter_qa().answer(body.question.strip(), case)


# ---------- interview workflow ----------

@app.post("/api/cases/{case_id}/invite/draft")
def draft_invite(case_id: str, body: InviteDraftRequest):
    with services.case_lock:
        case = _get_case(case_id)
        if case.get("pending_invite"):
            raise WorkflowError("A draft is already waiting for approval.")
        if case["stage"] not in ROUND_FOR_STAGE:
            raise WorkflowError("Record feedback for the current round first.")
        services.calendar().ensure_connected()

        draft = validate_invite({**body.model_dump(), "interview_round": ROUND_FOR_STAGE[case["stage"]]}, services.timezone())
        thread_id, event_id = str(uuid4()), uuid4().hex
        services.interview_workflow().start(thread_id, draft, event_id)
        case["pending_invite"] = {"thread_id": thread_id, "event_id": event_id, "draft": draft, "send_failed": False}
        case["candidate_name"] = draft["candidate_name"]
        _touch(case)
        return case


@app.post("/api/cases/{case_id}/invite/decision")
def decide_invite(case_id: str, body: InviteDecisionRequest):
    with services.case_lock:
        case = _get_case(case_id)
        pending = case.get("pending_invite")
        if not pending:
            raise WorkflowError("Review the interview details first.")

        try:
            result = services.interview_workflow().decide(pending["thread_id"], body.approve)
        except Exception as exc:
            logger.exception("Sending invite for case %s failed", case_id)
            pending["send_failed"] = True
            _touch(case)
            raise HTTPException(
                502, f"Invite could not be confirmed ({exc}). Check Google Calendar before retrying; a retry never sends twice."
            ) from exc

        if body.approve:
            if not isinstance(result, dict) or not result.get("event_id"):
                raise HTTPException(502, "Calendar event creation was not confirmed.")
            case["history"].append({
                "type": "invite", "round": pending["draft"]["interview_round"], "details": pending["draft"],
                "event": result, "at": datetime.now(services.timezone()).isoformat(),
            })
            case["stage"] = SENT_STAGES[case["stage"]]
        else:
            case["history"].append({
                "type": "invite_cancelled", "round": pending["draft"]["interview_round"],
                "at": datetime.now(services.timezone()).isoformat(),
            })
        case["pending_invite"] = None
        _touch(case)
        return case


@app.post("/api/cases/{case_id}/feedback")
def submit_feedback(case_id: str, body: FeedbackRequest):
    with services.case_lock:
        case = _get_case(case_id)
        decision = body.decision
        if decision == "PASS" and case["stage"] == "HR_SCHEDULED":
            decision = "SELECT"
        record_feedback(case, decision, body.note, services.timezone())
        _touch(case)
        return case


@app.post("/api/cases/{case_id}/close")
def close_case(case_id: str, body: CloseCandidatureRequest):
    with services.case_lock:
        case = _get_case(case_id)
        close_candidature(case, body.note, services.timezone())
        _touch(case)
        logger.info("Candidature %s closed (%s)", case_id, case["candidature_closed"]["final_decision"])
        return case


# ---------- Google Calendar OAuth ----------

@app.post("/api/calendar/client-secret")
async def upload_client_secret(file: UploadFile = File(...)):
    try:
        services.calendar().save_client_secrets(await file.read(64 * 1024))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return services.calendar().status()


@app.get("/api/calendar/auth-url")
def calendar_auth_url():
    return {"url": services.calendar().authorization_url()}


@app.post("/api/calendar/disconnect")
def calendar_disconnect():
    services.calendar().disconnect()
    return services.calendar().status()


@app.get("/")
@app.get("/api/calendar/oauth/callback")
def oauth_callback(request: Request):
    params = request.query_params
    if "code" not in params and "error" not in params:
        return {"service": "Recruitment Management System API", "docs": "/docs"}
    target = f"{settings.frontend_url}/settings"
    if "error" in params:
        return RedirectResponse(f"{target}?calendar=error&reason={quote(params['error'])}")
    try:
        services.calendar().complete_authorization(str(request.url))
    except Exception as exc:
        logger.exception("Google OAuth callback failed")
        return RedirectResponse(f"{target}?calendar=error&reason={quote(str(exc)[:200])}")
    return RedirectResponse(f"{target}?calendar=connected")
