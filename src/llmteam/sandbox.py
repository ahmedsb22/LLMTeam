"""Filesystem sandboxing helpers.

Every path produced by a model is untrusted. :func:`safe_path` resolves a candidate path and
refuses anything that escapes the configured workspace, including ``..`` traversal and
symlinks pointing outside.
"""

from __future__ import annotations

from pathlib import Path

from llmteam.errors import SandboxViolation


def safe_path(root: Path, candidate: str | Path, *, must_exist: bool = False) -> Path:
    """Resolve ``candidate`` under ``root`` or raise :class:`SandboxViolation`."""
    root_resolved = Path(root).expanduser().resolve()
    root_resolved.mkdir(parents=True, exist_ok=True)

    raw = Path(candidate)
    target = raw if raw.is_absolute() else root_resolved / raw
    resolved = target.expanduser().resolve()

    if resolved != root_resolved and root_resolved not in resolved.parents:
        raise SandboxViolation(
            f"path escapes the sandbox: {candidate!r}",
            hint=f"Only paths inside {root_resolved} are writable.",
        )
    if must_exist and not resolved.exists():
        raise SandboxViolation(
            f"path does not exist: {candidate!r}",
            hint=f"Create it under {root_resolved} first.",
        )
    return resolved


def relative_display(root: Path, path: Path) -> str:
    """Return a POSIX-style path relative to ``root`` for logs and API payloads."""
    try:
        return path.resolve().relative_to(Path(root).resolve()).as_posix()
    except ValueError:
        return path.name
