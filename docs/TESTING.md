# Testing

## 1. Backend unit and integration tests (pytest)

```bash
cd backend
.venv/bin/pytest -q
```

48 tests covering: text extraction and cleaning, section detection, argmax matching and scoring, named scores and suitability, analytics, job openings (slots, upload, replace confirmation, duplicate-JD guard, per-job case separation), interview lifecycle, closing candidatures and persistence, LLM fallback, configuration. `test_qa_integration.py` runs the real BGE and cross-encoder models (downloaded on first run, cached in CI).

## 2. Frontend type-check and build

```bash
cd frontend
npm run build
```

## 3. End-to-end job-opening test (real models, separate database)

Runs 45 checks against a live backend: four openings, multiple resumes per JD, evidence/score consistency, replacement with confirmation, no mixing between openings, per-opening analytics, Ask AI and invite setup messages, and the original one-off endpoint. It fills the openings with sample JDs, so use a throwaway `DATA_DIR`:

```bash
cd backend
DATA_DIR=/tmp/rms-e2e CREDENTIALS_DIR=/tmp/rms-e2e-cred OPENROUTER_API_KEY= .venv/bin/uvicorn rms.api.main:app --port 8001 &
RMS_API=http://localhost:8001/api .venv/bin/python tests/e2e/e2e_jobs.py
```

Last result (2026-11-03): **45/45 passed**.

## 4. Manual checks that need real accounts

These cannot be automated without your credentials; run them once keys are configured:

| Check | How |
|---|---|
| Ask AI | Settings → add OpenRouter key → Save & test; open a candidate → Ask AI → answer cites `[R12]`/`[JD4]` lines |
| Google Meet invite | Settings → upload OAuth JSON → Connect; candidate → Send Interview Invite → fill form → Approve → event and Meet link appear in Google Calendar and in the history |
| Docker | `docker compose up --build` → http://localhost:8080 → repeat a job-opening evaluation |

## CI

`.github/workflows/ci.yml` runs on every push and pull request to `main`: backend tests, frontend build, secret scan (gitleaks) and both Docker image builds.
