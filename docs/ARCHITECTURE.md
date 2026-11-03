# Architecture

## Diagram

```mermaid
flowchart LR
    R[Recruiter browser] -->|HTTPS| N

    subgraph FE[Frontend container]
        N[nginx<br/>optional password gate] --> S[React SPA<br/>TypeScript + Vite build]
    end

    N -->|/api/*| API

    subgraph BE[Backend container]
        API[FastAPI] --> ING[Ingestion<br/>PDF/DOCX → lines → sections]
        API --> JOBS[Job openings<br/>active JD per slot]
        JOBS --> PIPE
        ING --> PIPE[Matching pipeline<br/>BGE embeddings · argmax · 0.70 threshold]
        API --> QA[Ask AI<br/>Qdrant + cross-encoder]
        API --> WF[Interview workflow<br/>LangGraph + human approval]
    end

    QA -->|HTTPS| OR[(OpenRouter LLM)]
    WF -->|OAuth| GC[(Google Calendar / Meet)]

    subgraph DATA[DATA_DIR volume]
        DB[(SQLite<br/>cases · job_openings)]
        CK[(LangGraph checkpoints)]
        VS[(Qdrant index)]
        UP[(Uploaded JDs / resumes)]
    end

    PIPE --> DB
    PIPE --> UP
    PIPE --> VS
    WF --> CK
```

## Component view

```
Browser (React SPA)
   │  HTTPS
   ▼
nginx (frontend container) ── static files: /, /assets/*
   │  /api/*  (reverse proxy)
   ▼
FastAPI (backend container, uvicorn)
   ├── ingestion   PDF/DOCX → text → clean lines → sections (config/section_aliases.yaml)
   ├── matching    BGE embeddings → argmax JD-line ↔ resume-line → threshold 0.70 → report
   ├── jobs        4 openings, active JD per opening, reuse for many resumes
   ├── retrieval   Qdrant (embedded) + cross-encoder rerank → evidence for Ask AI
   ├── llm         OpenRouter → Groq → Azure OpenAI fallback chain
   ├── workflow    stage lifecycle, LangGraph invite graph (human approval), Google Calendar/Meet
   └── analytics   dashboard figures computed from stored cases
   │
   ▼
DATA_DIR volume: SQLite (cases, job_openings, checkpoints) · Qdrant files · uploads
```

## Evaluation flow (one resume for a job opening)

1. `POST /api/jobs/{slot}/cases` with the resume.
2. `jobs.load_job_jd` reads the opening's stored JD file — the recruiter never re-uploads it.
3. `pipeline.analyze_case` (unchanged matching logic): extract and clean both documents, assign sections, embed each line with BGE, take the argmax resume line for every JD line, mark matched at similarity ≥ 0.70, build the report (overall, skills, experience, education, evidence, gaps).
4. The case id hashes job + JD text + resume text, so the same resume for two openings gives two separate records, and re-evaluating within one opening updates its own record.
5. JD and resume lines are indexed in Qdrant for Ask AI; the case is saved in SQLite tagged with `job_id`.

## Interview workflow

`READY_L1 → L1_SCHEDULED → READY_L2 → L2_SCHEDULED → READY_HR → HR_SCHEDULED → CLOSED_SELECTED | CLOSED_REJECTED → candidature closed`

Inviting runs a LangGraph graph `prepare → approve (interrupt) → send`. The graph pauses until the recruiter approves; only then is the Google Calendar event (with Meet link) created, with an idempotent event id so a retry never sends twice. Feedback (PASS/REJECT) moves the stage; no LLM ever schedules or decides.

## Design decisions

- **Argmax matching (kept by the product owner)**: every JD line takes its most similar resume line; reuse of one resume line is reported, not prevented.
- **Models load once** per process (lazy singletons behind a lock) and are baked into the Docker image.
- **SQLite + embedded Qdrant** keep local setup to zero services. They are single-writer: run one backend replica, or move to PostgreSQL + Qdrant server / Azure AI Search to scale out (see DEPLOYMENT.md).
- **Secrets** only from environment variables in containers; never in the image or repository.
