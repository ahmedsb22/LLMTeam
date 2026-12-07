"""Sandbox and workspace file tool tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from llmteam.errors import SandboxViolation
from llmteam.sandbox import relative_display, safe_path
from llmteam.tools.files import list_workspace, read_workspace_file, write_workspace_file


def test_traversal_is_blocked(tmp_path: Path) -> None:
    with pytest.raises(SandboxViolation):
        safe_path(tmp_path, "../escape.txt")


def test_absolute_path_outside_root_is_blocked(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside.txt"
    with pytest.raises(SandboxViolation):
        safe_path(tmp_path / "ws", outside)


def test_relative_path_resolves_inside_root(tmp_path: Path) -> None:
    resolved = safe_path(tmp_path, "nested/file.md")
    assert resolved.is_relative_to(tmp_path.resolve())


def test_write_then_read_roundtrip(tmp_path: Path) -> None:
    written = write_workspace_file(tmp_path, "notes/brief.md", "# Brief\n\nContent")
    assert written.ok, written.error
    read = read_workspace_file(tmp_path, "notes/brief.md")
    assert read.ok
    assert read.data["content"].startswith("# Brief")


def test_write_rejects_disallowed_extension(tmp_path: Path) -> None:
    result = write_workspace_file(tmp_path, "payload.exe", "binary")
    assert not result.ok
    assert "extension" in (result.error or "")


def test_write_respects_overwrite_flag(tmp_path: Path) -> None:
    assert write_workspace_file(tmp_path, "a.md", "one").ok
    result = write_workspace_file(tmp_path, "a.md", "two", overwrite=False)
    assert not result.ok


def test_read_missing_file_fails_cleanly(tmp_path: Path) -> None:
    result = read_workspace_file(tmp_path, "missing.md")
    assert not result.ok
    assert result.error


def test_list_workspace_is_recursive(tmp_path: Path) -> None:
    write_workspace_file(tmp_path, "a/one.md", "1")
    write_workspace_file(tmp_path, "a/b/two.md", "2")
    result = list_workspace(tmp_path)
    assert result.ok
    assert sorted(result.data["files"]) == ["a/b/two.md", "a/one.md"]


def test_relative_display(tmp_path: Path) -> None:
    path = tmp_path / "x" / "y.md"
    path.parent.mkdir(parents=True)
    path.write_text("x", encoding="utf-8")
    assert relative_display(tmp_path, path) == "x/y.md"
