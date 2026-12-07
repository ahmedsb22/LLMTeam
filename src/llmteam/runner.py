"""Background run manager shared by the API and the CLI.

A crew run takes tens of seconds to a few minutes — far longer than an HTTP request should
block. :class:`RunManager` accepts work, returns an id immediately, executes on a bounded thread
pool and exposes status polling. It is deliberately process-local: swap it for Celery/RQ/Arq
when you need horizontal scaling (see ``documentation/11-commercialization.md``).
"""

from __future__ import annotations

import threading
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any

from llmteam.config import Settings, get_settings
from llmteam.crew.research_crew import run_research
from llmteam.errors import RunNotFoundError
from llmteam.logging import get_logger
from llmteam.memory import Store
from llmteam.models import ResearchBrief, RunRecord, RunStatus

log = get_logger(__name__)


class RunManager:
    """Submit research runs, poll them, and keep the most recent results in memory."""

    def __init__(self, settings: Settings | None = None, *, max_workers: int = 2) -> None:
        self.settings = settings or get_settings()
        self.settings.ensure_directories()
        self.store = Store(self.settings.runs / "llmteam.sqlite3")
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="llmteam-run")
        self._futures: dict[str, Future[RunRecord]] = {}
        self._lock = threading.Lock()

    # ---- submission ------------------------------------------------------
    def submit(self, brief: ResearchBrief, *, dry_run: bool = False) -> RunRecord:
        """Queue a run and return its ``queued`` record immediately."""
        placeholder = RunRecord(run_id=f"pending-{id(brief)}", brief=brief, status=RunStatus.QUEUED)
        future = self._pool.submit(self._execute, brief, dry_run)
        with self._lock:
            self._futures[placeholder.run_id] = future
        placeholder.guardrail_notes.append(f"queued as {placeholder.run_id}")
        return placeholder

    def submit_and_wait(self, brief: ResearchBrief, *, dry_run: bool = False) -> RunRecord:
        """Run synchronously (used by the CLI)."""
        return self._execute(brief, dry_run)

    def _execute(self, brief: ResearchBrief, dry_run: bool) -> RunRecord:
        return run_research(brief, self.settings, dry_run=dry_run, store=self.store)

    # ---- lookup ----------------------------------------------------------
    def get(self, run_id: str) -> RunRecord:
        record = self.store.get_run(run_id)
        if record is None:
            raise RunNotFoundError(
                f"unknown run id: {run_id}", hint="GET /v1/runs lists the most recent runs."
            )
        return record

    def list(self, limit: int = 20, status: RunStatus | None = None) -> list[RunRecord]:
        return self.store.list_runs(limit=limit, status=status)

    def shutdown(self, wait: bool = False) -> None:
        self._pool.shutdown(wait=wait, cancel_futures=False)

    # ---- diagnostics -----------------------------------------------------
    def stats(self) -> dict[str, Any]:
        with self._lock:
            pending = sum(1 for future in self._futures.values() if not future.done())
        return {"pending": pending, "workers": self._pool._max_workers}
