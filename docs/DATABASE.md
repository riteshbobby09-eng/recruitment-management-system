# Data storage

All persistent data lives under `DATA_DIR` (default `<project>/data`, `/app/data` in Docker — mount a volume there).

| Path | What |
|---|---|
| `rms.sqlite3` | Cases and job openings (tables below) |
| `workflow_checkpoints.sqlite3` | LangGraph state of interview invites awaiting approval (managed by `langgraph-checkpoint-sqlite`) |
| `qdrant/` | Embedded Qdrant index of JD and resume lines for Ask AI |
| `uploads/jd/`, `uploads/resumes/` | Original files, stored as `<document id>.<ext>` (user filenames never form a path) |

`CREDENTIALS_DIR` (default `<project>/credentials`) holds the Google OAuth client JSON and token, file mode `600`.

## Tables in `rms.sqlite3`

### `cases`
| Column | Type | Notes |
|---|---|---|
| `id` | TEXT PK | sha256 of (job + JD text + resume text), 24 hex chars. Same inputs → same case. |
| `created_at`, `updated_at` | TEXT | ISO-8601 with timezone |
| `data` | TEXT (JSON) | Whole case document |

Case document keys: `job_id` (1–4 or null for one-off evaluations), `jd_doc_id`, `resume_doc_id`, `jd_filename`, `resume_filename`, `candidate_name`, `stage`, `metadata` (experience, email, name, job title), `report` (scores, sections, suitability, top evidence, missing requirements, reuse), `matches` (one per JD line), `history` (invites, feedback, closure), `pending_invite`, `candidature_closed`.

### `job_openings`
| Column | Type | Notes |
|---|---|---|
| `slot` | INTEGER PK | 1–4, created on first start |
| `data` | TEXT (JSON) | `title`, `jd` (`jd_doc_id`, `filename`, `suffix`, `uploaded_at`), `previous_jds` (replaced JDs with `replaced_at`), `updated_at` |

## Migrations

Tables are created with `CREATE TABLE IF NOT EXISTS` when the API starts, and new JSON fields are optional with defaults applied on read (`rms/analytics.py: ensure_report_fields`). So upgrading the app needs no migration step and existing data keeps working. When moving to a server database (Azure Database for PostgreSQL, see DEPLOYMENT.md), introduce Alembic migrations at that point.

## Backup and reset

- Backup: copy the whole `DATA_DIR` while the app is stopped (or `docker run --rm -v rms_rms-data:/d -v $PWD:/b alpine tar czf /b/rms-data.tgz -C /d .`).
- Reset to empty: stop the app and delete `DATA_DIR`.
