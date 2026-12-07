"""Structured logging with per-run correlation identifiers.

The package never uses ``print``. Logs are JSON by default (ready for Loki/Datadog/CloudWatch)
and human-readable when ``LLMTEAM_LOG_JSON=false``.
"""

from __future__ import annotations

import logging
import sys
from contextvars import ContextVar
from typing import Any, cast

import structlog

_run_id: ContextVar[str | None] = ContextVar("run_id", default=None)


def bind_run(run_id: str) -> None:
    """Attach ``run_id`` to every log line emitted from the current context."""
    _run_id.set(run_id)


def current_run_id() -> str | None:
    return _run_id.get()


def _add_run_id(_logger: Any, _name: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    run_id = _run_id.get()
    if run_id:
        event_dict.setdefault("run_id", run_id)
    return event_dict


def configure_logging(level: str = "INFO", *, json_logs: bool = True) -> None:
    """Idempotently configure stdlib logging and structlog."""
    numeric = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=numeric,
        force=True,
    )
    for noisy in ("httpx", "httpcore", "urllib3", "asyncio", "LiteLLM", "litellm"):
        logging.getLogger(noisy).setLevel(max(numeric, logging.WARNING))

    renderer: Any = (
        structlog.processors.JSONRenderer()
        if json_logs
        else structlog.dev.ConsoleRenderer(colors=sys.stderr.isatty())
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            cast(Any, _add_run_id),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(numeric),
        # No bound stream: the logger resolves ``sys.stdout`` at write time, so log capture
        # (pytest, uvicorn, supervisord) always sees the current stream.
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str = "llmteam") -> structlog.stdlib.BoundLogger:
    """Return a bound structlog logger."""
    return structlog.get_logger(name)
