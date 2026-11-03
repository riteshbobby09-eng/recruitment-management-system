import json
import sqlite3
from contextlib import closing
from pathlib import Path

JOB_SLOTS = (1, 2, 3, 4)


def empty_job(slot: int) -> dict:
    return {"slot": slot, "title": None, "jd": None, "previous_jds": [], "updated_at": None}


class JobRepository:
    """The recruiter's job openings, one JSON document per slot, in the same SQLite file as the cases."""

    def __init__(self, db_path: Path):
        self._db_path = db_path
        with closing(self._connect()) as conn, conn:
            conn.execute("CREATE TABLE IF NOT EXISTS job_openings (slot INTEGER PRIMARY KEY, data TEXT NOT NULL)")
            for slot in JOB_SLOTS:
                conn.execute(
                    "INSERT OR IGNORE INTO job_openings (slot, data) VALUES (?, ?)", (slot, json.dumps(empty_job(slot)))
                )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path, timeout=10)

    def get(self, slot: int) -> dict | None:
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT data FROM job_openings WHERE slot = ?", (slot,)).fetchone()
        return json.loads(row[0]) if row else None

    def list(self) -> list[dict]:
        with closing(self._connect()) as conn:
            rows = conn.execute("SELECT data FROM job_openings ORDER BY slot").fetchall()
        return [json.loads(data) for (data,) in rows]

    def save(self, job: dict) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute("UPDATE job_openings SET data = ? WHERE slot = ?", (json.dumps(job, ensure_ascii=False), job["slot"]))
