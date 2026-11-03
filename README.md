# Recruitment Management System (RMS)

AI-assisted recruiter dashboard: semantic JD–resume matching with line-level evidence, four job openings with reusable JDs, recruiter Q&A over the evidence, and a human-approved interview workflow (Round 1 → Round 2 → HR → Final decision → Close candidature) with Google Calendar/Meet invites.

| Layer | Technology |
|---|---|
| Frontend | React 18 + TypeScript (Vite), Recharts, served by nginx in Docker |
| Backend | Python 3.13, FastAPI, Pydantic |
| Matching | BGE `bge-base-en-v1.5` embeddings, argmax line matching, threshold 0.70 |
| Retrieval / Q&A | Qdrant (embedded) + cross-encoder rerank, OpenRouter LLM (Groq / Azure OpenAI fallback) |
| Workflow | LangGraph with a human-approval interrupt, SQLite checkpoints |
| Storage | SQLite (`data/rms.sqlite3`), uploaded files under `data/uploads/` |

Docs: [Architecture (diagram)](docs/ARCHITECTURE.md) · [API](docs/API.md) · [Database](docs/DATABASE.md) · [Testing](docs/TESTING.md) · [Deployment](docs/DEPLOYMENT.md) · [Code audit](docs/AUDIT.md)

## Quick start with Docker (same images as Azure)

Prerequisite: Docker Desktop.

```bash
cp backend/.env.example backend/.env   # add OPENROUTER_API_KEY; set GOOGLE_REDIRECT_URI for :8080 (see the file)
docker compose up --build
```

Open http://localhost:8080. API docs: http://localhost:8000/docs. The first build downloads the models into the image (~10 minutes); later starts take seconds. Data persists in the `rms-data` volume.

## Local development (no Docker)

Prerequisites: Python 3.13, Node 20+.

```bash
# Backend (first start downloads ~550 MB of model weights)
cd backend
python3.13 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
cp .env.example .env                  # then set OPENROUTER_API_KEY, or add it on the Settings page
.venv/bin/uvicorn rms.api.main:app --port 8000 --reload --reload-dir rms

# Frontend (second terminal)
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

## Using the app

1. **Dashboard → Job openings**: four slots. Pick a slot and upload its JD once (title is read from the JD, or type your own).
2. **Upload JD & Resume**: add one or many resumes; each is evaluated against the selected opening's active JD. Replacing a JD needs confirmation; earlier candidates keep their records.
3. **Candidate page**: match score, Skills / Experience / Education scores, section-wise JD ↔ resume evidence, interview pipeline, Ask AI.
4. **Send Interview Invite**: schedule each round (Google Meet), record feedback, final decision, close candidature.
5. **Candidate reports / Evaluation history**: filter by job opening; closed candidatures are listed separately.

### Google Calendar
1. Google Cloud Console → APIs & Services → enable **Google Calendar API**.
2. Credentials → OAuth client (Desktop or Web) → download the JSON.
3. In the app: **Settings → upload the JSON → Connect Google Calendar**. The redirect URI must match `GOOGLE_REDIRECT_URI`.

## Tests

```bash
cd backend && .venv/bin/pytest          # 48 unit + integration tests
cd frontend && npm run build            # TypeScript check + production build
```

End-to-end job-opening test against a separate test database: see [docs/TESTING.md](docs/TESTING.md).

## How the score works

Each JD line is matched to its single most similar resume line (argmax of BGE cosine similarity). A JD line counts as matched at similarity ≥ 0.70 (`SIMILARITY_THRESHOLD`). Several JD lines may share one resume line. Section scores are the share of that section's JD lines that are matched. The result is semantic coverage, not a hiring decision; every interview invite needs explicit recruiter approval.

## Project layout

```
backend/            FastAPI app (rms/), tests/, Dockerfile, requirements*.txt, .env.example
  rms/api/          HTTP endpoints and request schemas
  rms/ingestion/    PDF/DOCX extraction, cleaning, sections, metadata
  rms/matching/     BGE models, argmax matcher, scoring
  rms/retrieval/    Qdrant evidence store, recruiter Q&A
  rms/workflow/     case + job repositories, interview lifecycle, LangGraph, Google Calendar
  rms/jobs.py       job openings and JD reuse
frontend/           React app (src/), Dockerfile, nginx.conf.template
docs/               architecture, API, database, testing, deployment, audit
.github/workflows/  CI (tests, build, secret scan, images) and manual Azure deploy template
docker-compose.yml  full stack locally
```

## Security notes

- `backend/.env`, `data/` and `credentials/` are git-ignored: API keys, OAuth tokens and candidate files are never committed.
- In Docker/Azure, keys come from environment variables (Key Vault in Azure) and the Settings page cannot write keys (`ALLOW_UI_KEY_ENTRY=false`).
- There is no per-user login yet (planned: Microsoft Entra ID). For test deployments, set `ACCESS_PASSWORD` (and `ADMIN_PASSWORD`) on the frontend container to require a shared sign-in; see [DEPLOYMENT.md](docs/DEPLOYMENT.md#password-gate-for-test-deployments).
