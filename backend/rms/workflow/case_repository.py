import json
import sqlite3
from contextlib import closing
from pathlib import Path

from rms.matching.scoring import summarize_scores

SUMMARY_FIELDS = (
    "id", "created_at", "updated_at", "jd_filename", "resume_filename",
    "candidate_name", "stage",
)


class CaseRepository:
    """Stores each JD/resume case as one JSON document in SQLite."""

    def __init__(self, db_path: Path):
        self._db_path = db_path
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS cases ("
                " id TEXT PRIMARY KEY, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, data TEXT NOT NULL)"
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path, timeout=10)

    def get(self, case_id: str) -> dict | None:
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT data FROM cases WHERE id = ?", (case_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def save(self, case: dict) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "INSERT INTO cases (id, created_at, updated_at, data) VALUES (?, ?, ?, ?)"
                " ON CONFLICT(id) DO UPDATE SET updated_at = excluded.updated_at, data = excluded.data",
                (case["id"], case["created_at"], case["updated_at"], json.dumps(case, ensure_ascii=False)),
            )

    def list_all(self) -> list[dict]:
        """Every case, most recently updated first."""
        with closing(self._connect()) as conn:
            rows = conn.execute("SELECT data FROM cases ORDER BY updated_at DESC").fetchall()
        return [json.loads(data) for (data,) in rows]

    def list_summaries(self) -> list[dict]:
        return [summarize_case(case) for case in self.list_all()]


def summarize_case(case: dict) -> dict:
    metadata, report = case["metadata"], case["report"]
    return {
        **{k: case.get(k) for k in SUMMARY_FIELDS},
        # Cases saved before name extraction existed fall back to the resume's metadata.
        "candidate_name": case.get("candidate_name") or metadata.get("candidate_name"),
        "candidate_email": metadata["candidate_email"],
        "job_title": metadata.get("job_title"),
        "jd_doc_id": case.get("jd_doc_id"),
        "job_id": case.get("job_id"),
        "experience_status": metadata["experience_status"],
        "closed_at": (case.get("candidature_closed") or {}).get("at"),
        "semantic_score": report["semantic_score"],
        "matched_jd": report["matched_jd"],
        "total_jd": report["total_jd"],
        **summarize_scores(report),
    }
