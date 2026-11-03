# RMS — Project Audit (Phase 1, step 1)

Date: 2026-11-03 · Scope: `backend/`, `frontend/`, `JD_Resume_open_router_grapq_Recruiter_Workflow_Aligned.ipynb`
Status: audit only — no existing code changed.

## 1. What already exists

| Area | Current state | Verdict |
|---|---|---|
| Architecture | Notebook already refactored into `backend/rms/` packages: `ingestion`, `matching`, `retrieval`, `llm`, `workflow`, `api` | Good, keep |
| API | FastAPI, 14 endpoints: cases, Q&A, invite draft/decision, feedback, settings, Google OAuth | Good, extend |
| Embeddings | BGE `bge-base-en-v1.5`, loaded **once** (lazy singleton + lock), warmed up in a background thread | Good — the notebook's repeated loading is already fixed |
| Matching | Argmax per JD line, threshold 0.70, reuse reported | **Not one-to-one** (see §2) |
| Q&A | Qdrant retrieval → cross-encoder rerank → LLM with citation rules and prompt-injection guard; OpenRouter → Groq → Azure OpenAI fallback | Good |
| Interview workflow | LangGraph `prepare → approve (human interrupt) → send`, SQLite checkpoints, idempotent Google Meet invite | Good, enterprise-grade pattern |
| Storage | SQLite (cases as JSON), embedded Qdrant on disk, files under `data/` | Fine locally, **not cloud-ready** (§5) |
| Frontend | React 18 + Vite + TS: Dashboard (KPIs + table), New analysis, Case detail (Report / Q&A / Interview / History), Settings | Works; needs the dashboard redesign |
| Tests | 18 backend tests (pytest); no frontend tests | Good base |

## 2. Matching logic — the main finding

`rms/matching/matcher.py` does `similarity.argmax(axis=1)`: each JD line independently takes its best resume line.
That is **many-to-one**, so one strong resume line can "prove" several JD requirements (the `Reuse ×2` badge).
"Argmax-based one-to-one" is a contradiction — argmax alone can never guarantee one-to-one.

Options:

| Mode | How | Pros | Cons |
|---|---|---|---|
| A. `argmax` (today) | best resume line per JD line | simple, generous | inflates score when one line is reused |
| B. `one_to_one` (recommended) | Hungarian assignment (`scipy.optimize.linear_sum_assignment`) on the similarity matrix, then keep pairs ≥ 0.70 | each resume line proves at most one requirement; maximises total similarity; still deterministic | slightly lower scores; if JD has more lines than the resume, extra JD lines go unmatched |
| C. Greedy one-to-one | sort all pairs by similarity, take highest unused | easy to explain | not globally optimal |

Recommendation: implement **B** behind a `MATCHING_MODE=one_to_one|argmax` setting (default `one_to_one`),
keep argmax's best line as the *closest evidence* shown for unmatched requirements, and add tests that prove no resume line is reused.

## 3. Scores the dashboard needs vs. what the backend returns

| Required on dashboard | Backend today | Gap |
|---|---|---|
| Overall match score | `report.semantic_score` | none |
| Skills / Experience / Education score | `report.sections[]` (skills, work_experience, education_qualification) | expose as named fields |
| Candidate suitability | — | add band: Strong ≥ 75, Good ≥ 60, Partial ≥ 40, Weak < 40 (configurable) |
| Section-wise evidence + missing requirements | `matches[]` | add `missing_requirements[]` per section |
| Candidate name | only set when an invite is drafted | extract from resume header at analysis time |
| Job title | not extracted | extract from JD (first heading / "Job title:") |
| Analytics (pie, bars, trends) | — | add `GET /api/analytics` (stage counts, score distribution, section averages, evaluations per day) |
| Recent activity (last 5) | `GET /api/cases` (sorted) | add name, job title, suitability to summaries |

All displayed numbers will come from these fields, so scores and evidence stay consistent by construction.

## 4. Code-quality findings

| # | Finding | Where | Severity | Fix |
|---|---|---|---|---|
| 1 | Argmax is not one-to-one | `matching/matcher.py` | High | §2 |
| 2 | Candidate name / job title not extracted | `ingestion/metadata.py` | High (dashboard) | add extractors + tests |
| 3 | `langchain-core` installed but never imported | `requirements.txt` | Low | use it for the Q&A prompt/chain (`ChatPromptTemplate` + runnable), or drop it |
| 4 | JD re-embedded for every resume | `pipeline.py` | Medium | cache JD embeddings by `jd_doc_id` |
| 5 | Whole analysis (incl. embedding) runs under global `case_lock` | `api/main.py:141` | Medium | lock only the read-modify-write of the case |
| 6 | `logging.basicConfig` in API module; plain-text logs, no request IDs | `api/main.py:22` | Medium | central logging config, JSON logs in prod, request-ID middleware, App Insights later |
| 7 | No authentication; every caller sees every case | API | High before deploy | Microsoft Entra ID (Azure) sign-in before going live |
| 8 | Settings page writes API keys to `.env` | `config.update_env_file` | OK locally | already disabled via `ALLOW_UI_KEY_ENTRY=false`; use Key Vault in Azure |
| 9 | Google OAuth pending flows kept in memory | `workflow/calendar.py` | Medium in cloud | fine on one replica; persist if scaled |
| 10 | One Google token for the whole app | `credentials/` | Medium | per-recruiter tokens once auth exists |
| 11 | One case = one JD + one resume (JD re-uploaded each time) | data model | Medium | later: Job entity with many resumes (bulk screening) |
| 12 | Notebook: duplicate `get_secret`, 5 `pip install` cells, Colab `drive.mount` | notebook | Low | keep notebook as reference only; app code is the source of truth |
| 13 | No frontend tests / lint | `frontend/` | Low | add type-check + build in CI |

## 5. Cloud-readiness (input for the Azure phase — not started)

- Model weights (~550 MB) download on first start → bake them into the Docker image.
- SQLite + embedded Qdrant on local disk → single replica only. Path: Azure Database for PostgreSQL + Qdrant server (or Azure AI Search) when scaling.
- Secrets → Azure Key Vault; config → environment variables; logs → Application Insights.
- Candidate PII (emails, resumes) → private storage, HTTPS only, retention policy.

## 6. Proposed Phase 1 plan (local only)

1. Put the project under git (baseline commit) so every change is reviewable and reversible.
2. Run the existing 18 tests to confirm the baseline works on this Mac.
3. Backend: one-to-one matching (§2), named scores + suitability, name/job-title extraction, `/api/analytics`, richer summaries — each with tests.
4. Frontend: new recruiter dashboard (analytics home, match-and-evidence page, Ask AI side panel, interview invite), charts with Recharts, using only real API data.
5. Run everything on localhost; test upload → scores → evidence → charts → Q&A → Google Meet invite.
6. Fix bugs, then **your approval** before any Docker/GitHub/Azure work.
