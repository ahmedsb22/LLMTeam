"""Sandboxed Python execution.

Disabled by default (``LLMTEAM_ALLOW_CODE_EXECUTION=true`` opts in). Even when enabled the
child process runs with ``-I`` (isolated: no user site-packages, no ``PYTHON*`` env), a hard
wall-clock timeout, a capped output and a scrubbed environment. It is **not** a security
boundary — for untrusted code use a container or a gVisor/Firecracker sandbox; see
``documentation/10-security-and-compliance.md``.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from llmteam.models import ToolResult

DENIED_MODULES = ("subprocess", "socket", "ctypes", "shutil", "multiprocessing")


def _scrubbed_env(workspace: Path) -> dict[str, str]:
    env = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONIOENCODING": "utf-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "TMPDIR": str(workspace),
    }
    return env


def run_python(
    code: str,
    *,
    enabled: bool,
    workspace: Path,
    timeout_s: float = 10.0,
    max_output_chars: int = 4000,
) -> ToolResult:
    """Execute ``code`` in an isolated interpreter and capture stdout/stderr."""
    started = time.perf_counter()
    if not enabled:
        return ToolResult(
            tool="python.exec",
            ok=False,
            error="code execution is disabled",
            duration_ms=0,
        )

    workspace.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", suffix=".py", dir=workspace, delete=False, encoding="utf-8"
    ) as handle:
        handle.write(code)
        script = Path(handle.name)

    try:
        completed = subprocess.run(
            [sys.executable, "-I", str(script)],
            capture_output=True,
            text=True,
            timeout=timeout_s,
            cwd=workspace,
            env=_scrubbed_env(workspace),
            check=False,
        )
        stdout = completed.stdout[:max_output_chars]
        stderr = completed.stderr[:max_output_chars]
        ok = completed.returncode == 0
        return ToolResult(
            tool="python.exec",
            ok=ok,
            summary=f"exit code {completed.returncode}",
            data={"stdout": stdout, "stderr": stderr, "returncode": completed.returncode},
            error=None if ok else stderr.strip()[:500] or f"exit code {completed.returncode}",
            duration_ms=int((time.perf_counter() - started) * 1000),
        )
    except subprocess.TimeoutExpired:
        return ToolResult(
            tool="python.exec",
            ok=False,
            error=f"execution exceeded {timeout_s}s",
            duration_ms=int((time.perf_counter() - started) * 1000),
        )
    finally:
        script.unlink(missing_ok=True)
