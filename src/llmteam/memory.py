"""Persistence: run records and long-term agent memory.

SQLite is used on purpose. It is transactional, zero-operations, ships with Python and is
good enough for single-node deployments up to a few hundred runs per hour; the repository
interface below is what a Postgres adapter would implement in a larger deployment.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from llmteam.models import RunRecord, RunStatus, utc_now

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id      TEXT PRIMARY KEY,
    status      TEXT NOT NULL,
    topic       TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    payload     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_runs_created_at ON runs (created_at DESC);

CREATE TABLE IF NOT EXISTS notes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    namespace   TEXT NOT NULL,
    content     TEXT NOT NULL,
    metadata    TEXT NOT NULL DEFAULT '{}',
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_notes_namespace ON notes (namespace, created_at DESC);
"""


class Store:
    """Thin SQLite repository for runs and notes."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    # ---- Runs ------------------------------------------------------------
    def save_run(self, record: RunRecord) -> None:
        now = utc_now().isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO runs (run_id, status, topic, created_at, updated_at, payload)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id) DO UPDATE SET
                    status = excluded.status,
                    updated_at = excluded.updated_at,
                    payload = excluded.payload
                """,
                (
                    record.run_id,
                    str(record.status),
                    record.brief.topic,
                    record.metrics.started_at.isoformat(),
                    now,
                    record.model_dump_json(),
                ),
            )

    def get_run(self, run_id: str) -> RunRecord | None:
        with self._connect() as conn:
            row = conn.execute("SELECT payload FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        return RunRecord.model_validate_json(row["payload"]) if row else None

    def list_runs(self, limit: int = 20, status: RunStatus | None = None) -> list[RunRecord]:
        query = "SELECT payload FROM runs"
        params: list[Any] = []
        if status is not None:
            query += " WHERE status = ?"
            params.append(str(status))
        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [RunRecord.model_validate_json(row["payload"]) for row in rows]

    # ---- Long-term notes -------------------------------------------------
    def add_note(self, content: str, *, namespace: str = "default", metadata: dict[str, Any] | None = None) -> int:
        with self._connect() as conn:
            cursor = conn.execute(
                "INSERT INTO notes (namespace, content, metadata, created_at) VALUES (?, ?, ?, ?)",
                (namespace, content, json.dumps(metadata or {}), utc_now().isoformat()),
            )
            return int(cursor.lastrowid or 0)

    def recent_notes(self, *, namespace: str = "default", limit: int = 5) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT content FROM notes WHERE namespace = ? ORDER BY id DESC LIMIT ?",
                (namespace, limit),
            ).fetchall()
        return [row["content"] for row in rows]
