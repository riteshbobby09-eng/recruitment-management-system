# Recruitment Management System (RMS)

AI-assisted recruiter dashboard: semantic JD–resume matching with line-level evidence, four job openings with reusable JDs, recruiter Q&A over the evidence, and a human-approved interview workflow (Round 1 → Round 2 → HR → Final decision → Close candidature) with Google Calendar/Meet invites.

**Live deployment:** Google Cloud (Compute Engine VM, Mumbai) with Docker Compose, Caddy HTTPS and automatic deploys from GitHub Actions. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

| Layer | Technology |
|---|---|
| Frontend | React 18 + TypeScript (Vite), Recharts, served by nginx in Docker |
| Backend | Python 3.13, FastAPI, Pydantic |
| Matching | BGE `bge-base-en-v1.5` embeddings, argmax line matching, threshold 0.70 |
| Retrieval / Q&A | Qdrant (embedded) + cross-encoder rerank; LLM via Groq (`qwen/qwen3.8-27b` first) with OpenRouter fallback |
| Workflow | LangGraph with a human-approval interrupt, SQLite checkpoints |
| Storage | SQLite (`data/rms.sqlite3`), uploaded files under `data/uploads/` |
| Hosting | Google Cloud Compute Engine (e2-standard-2, Ubuntu 24.04), Docker Compose, Caddy (Let's Encrypt) |
| CI/CD | GitHub Actions: CI on every push; CD to the GCP VM after CI passes (Workload Identity Federation, health check, auto-rollback) |

Docs: [Architecture (diagram)](docs/ARCHITECTURE.md) · [API](docs/API.md) · [Database](docs/DATABASE.md) · [Testing](docs/TESTING.md) · [Deployment (GCP)](docs/DEPLOYMENT.md) · [GCP runbook](deploy/gcp/README.md) · [Code audit](docs/AUDIT.md)

## Quick start with Docker (same images as production)

Prerequisite: Docker Desktop.

```bash
cp backend/.env.example backend/.env   # add GROQ_API_KEY and/or OPENROUTER_API_KEY; set GOOGLE_REDIRECT_URI for :8080 (see the file)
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
cp .env.example .env                  # then set an LLM key, or add it on the Settings page
.venv/bin/uvicorn rms.api.main:app --port 8000 --reload --reload-dir rms

# Frontend (second terminal)
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

## Deployment (Google Cloud)

```
git push main ─► CI (tests · build · secret scan) ─► CD - GCP production
                                                      │  OIDC login (no stored keys)
                                                      │  SSH via IAP to rms-vm
                                                      ▼
Internet ─443─► Caddy (HTTPS) ─► frontend (nginx + password gate) ─► backend (FastAPI, private)
                                                                       └─ volumes: data, credentials
```

- Every push to `main` that passes CI is deployed automatically to the VM; an unhealthy release is rolled back to the previous commit.
- Infrastructure, server setup and the manual runbook are in [`deploy/gcp/`](deploy/gcp/README.md); the workflow is [`.github/workflows/cd-gcp.yml`](.github/workflows/cd-gcp.yml).
- API keys, passwords and the Google OAuth client live only on the server (root-only files), never in Git.

## Using the app

1. **Dashboard → Job openings**: four slots. Pick a slot and upload its JD once (title is read from the JD, or type your own).
2. **Upload JD & Resume**: add one or many resumes; each is evaluated against the selected opening's active JD. Replacing a JD needs confirmation; earlier candidates keep their records.
3. **Candidate page**: match score, Skills / Experience / Education scores, section-wise JD ↔ resume evidence, interview pipeline, Ask AI.
4. **Send Interview Invite**: schedule each round (Google Meet), record feedback, final decision, close candidature.
5. **Candidate reports / Evaluation history**: filter by job opening; closed candidatures are listed separately.

### Google Calendar
1. Google Cloud Console → APIs & Services → enable **Google Calendar API**.
2. Credentials → OAuth client of type **Web application** → add the redirect URI shown on the Settings page (`https://<your-host>/api/calendar/oauth/callback`) → download the JSON. Desktop clients work only on localhost.
3. In the app (as admin): **Settings → upload the JSON → Connect Google Calendar**.

## Tests

```bash
cd backend && .venv/bin/pytest          # unit + integration tests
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
  rms/llm/          LLM providers and fallback chain (Groq, OpenRouter, optional Azure OpenAI)
  rms/workflow/     case + job repositories, interview lifecycle, LangGraph, Google Calendar
  rms/jobs.py       job openings and JD reuse
frontend/           React app (src/), Dockerfile, nginx.conf.template
deploy/gcp/         production compose override, Caddyfile, VM setup + deploy scripts, runbook
docs/               architecture, API, database, testing, deployment, audit
.github/workflows/  ci.yml (tests, build, secret scan, images) and cd-gcp.yml (deploy to GCP)
docker-compose.yml  full stack locally
```

## Security notes

- `backend/.env`, `data/` and `credentials/` are git-ignored: API keys, OAuth tokens and candidate files are never committed.
- In production, keys come from root-only env files on the VM and the Settings page cannot write keys (`ALLOW_UI_KEY_ENTRY=false`).
- GitHub Actions reaches GCP through Workload Identity Federation limited to this repository's `main` branch; the deploy account can only SSH to the VM through IAP. Only ports 80/443 are public.
- There is no per-user login yet. The site uses a shared password gate (`recruiter` for recruiters, `admin` for Settings); see [DEPLOYMENT.md](docs/DEPLOYMENT.md#password-gate).
