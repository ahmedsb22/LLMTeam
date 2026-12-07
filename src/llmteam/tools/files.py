"""Sandboxed workspace file tools.

The agents can read and write files, but only inside ``LLMTEAM_WORKSPACE_DIR``. Size limits and
an extension allowlist keep the tools from being turned into a general-purpose file API.
"""

from __future__ import annotations

import time
from pathlib import Path

from llmteam.models import ToolResult
from llmteam.sandbox import relative_display, safe_path

TEXT_SUFFIXES = {".md", ".txt", ".json", ".yaml", ".yml", ".csv", ".html", ".log", ".py", ".toml"}
MAX_WRITE_BYTES = 1_000_000
MAX_READ_BYTES = 1_000_000


def read_workspace_file(root: Path, path: str, *, max_chars: int = 20000) -> ToolResult:
    """Read a UTF-8 text file from the workspace."""
    started = time.perf_counter()
    try:
        target = safe_path(root, path, must_exist=True)
        if target.is_dir():
            raise ValueError(f"{path!r} is a directory")
        if target.stat().st_size > MAX_READ_BYTES:
            raise ValueError(f"file is larger than {MAX_READ_BYTES} bytes")
        content = target.read_text(encoding="utf-8", errors="replace")[:max_chars]
    except Exception as exc:
        return ToolResult(
            tool="files.read",
            ok=False,
            error=str(exc),
            duration_ms=int((time.perf_counter() - started) * 1000),
        )
    return ToolResult(
        tool="files.read",
        ok=True,
        summary=f"Read {relative_display(root, target)} ({len(content)} chars)",
        data={"path": relative_display(root, target), "content": content},
        duration_ms=int((time.perf_counter() - started) * 1000),
    )


def write_workspace_file(root: Path, path: str, content: str, *, overwrite: bool = True) -> ToolResult:
    """Write a text file into the workspace, creating parent directories."""
    started = time.perf_counter()
    try:
        target = safe_path(root, path)
        if target.suffix.lower() not in TEXT_SUFFIXES:
            raise ValueError(
                f"extension {target.suffix!r} is not allowed (allowed: {sorted(TEXT_SUFFIXES)})"
            )
        payload = content.encode("utf-8")
        if len(payload) > MAX_WRITE_BYTES:
            raise ValueError(f"content exceeds {MAX_WRITE_BYTES} bytes")
        if target.exists() and not overwrite:
            raise ValueError(f"{path!r} already exists and overwrite=False")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
    except Exception as exc:
        return ToolResult(
            tool="files.write",
            ok=False,
            error=str(exc),
            duration_ms=int((time.perf_counter() - started) * 1000),
        )
    return ToolResult(
        tool="files.write",
        ok=True,
        summary=f"Wrote {relative_display(root, target)} ({len(payload)} bytes)",
        data={"path": relative_display(root, target), "bytes": len(payload)},
        duration_ms=int((time.perf_counter() - started) * 1000),
    )


def list_workspace(root: Path, path: str = ".", *, limit: int = 100) -> ToolResult:
    """List files under a workspace directory (recursive, capped)."""
    started = time.perf_counter()
    try:
        target = safe_path(root, path)
        if target.is_file():
            entries = [relative_display(root, target)]
        else:
            entries = [
                relative_display(root, child)
                for child in sorted(target.rglob("*"))
                if child.is_file()
            ][:limit]
    except Exception as exc:
        return ToolResult(
            tool="files.list",
            ok=False,
            error=str(exc),
            duration_ms=int((time.perf_counter() - started) * 1000),
        )
    return ToolResult(
        tool="files.list",
        ok=True,
        summary=f"{len(entries)} file(s) under {path!r}",
        data={"files": entries},
        duration_ms=int((time.perf_counter() - started) * 1000),
    )
