"""Environment bootstrap — must run before CrewAI is imported.

CrewAI prints an interactive "View trace?" consent panel on first run and performs a version
check against PyPI. Both are undesirable in a service, a CLI pipeline or CI, so LLMTeam turns
them off unless the operator explicitly opts into telemetry. It also keeps CrewAI's internal
storage inside the repository instead of the user's home directory.
"""

from __future__ import annotations

import contextlib
import os
import sys
from pathlib import Path


def bootstrap_console() -> None:
    """Force UTF-8 on stdout/stderr.

    Windows consoles default to cp1252 and both CrewAI and Rich emit non-ASCII characters
    (arrows, bullets, emoji). Without this, `--help` raises ``UnicodeEncodeError`` as soon as
    output is piped. Safe to call repeatedly, and a no-op on streams that cannot be reconfigured.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            with contextlib.suppress(ValueError, OSError):
                reconfigure(encoding="utf-8", errors="replace")


def bootstrap_environment(base_dir: Path | None = None, *, telemetry: bool = False) -> None:
    """Apply safe, idempotent process-wide defaults for CrewAI and the console."""
    root = (base_dir or Path.cwd()).resolve()

    defaults = {
        "CREWAI_DISABLE_VERSION_CHECK": "true",
        "CREWAI_STORAGE_DIR": str(root / "runs" / ".crewai"),
        "CREWAI_TRACING_ENABLED": "true" if telemetry else "false",
        "OTEL_SDK_DISABLED": "false" if telemetry else "true",
        "CREWAI_TELEMETRY_OPT_OUT": "false" if telemetry else "true",
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8",
    }
    for key, value in defaults.items():
        # Never override an explicit operator decision.
        if key == "CREWAI_TRACING_ENABLED" and os.getenv(key):
            continue
        os.environ.setdefault(key, value)

    bootstrap_console()
