"""Store tests (runs and long-term notes)."""

from __future__ import annotations

from pathlib import Path

from llmteam.memory import Store
from llmteam.models import ResearchBrief, RunRecord, RunStatus


def _record(run_id: str, status: RunStatus = RunStatus.SUCCEEDED) -> RunRecord:
    return RunRecord(run_id=run_id, brief=ResearchBrief(topic="A valid topic"), status=status)


def test_roundtrip(tmp_path: Path) -> None:
    store = Store(tmp_path / "db.sqlite3")
    store.save_run(_record("run-1"))
    loaded = store.get_run("run-1")
    assert loaded is not None
    assert loaded.brief.topic == "A valid topic"


def test_upsert_updates_status(tmp_path: Path) -> None:
    store = Store(tmp_path / "db.sqlite3")
    store.save_run(_record("run-1", RunStatus.QUEUED))
    store.save_run(_record("run-1", RunStatus.SUCCEEDED))
    assert store.get_run("run-1").status is RunStatus.SUCCEEDED  # type: ignore[union-attr]


def test_list_and_filter(tmp_path: Path) -> None:
    store = Store(tmp_path / "db.sqlite3")
    store.save_run(_record("a", RunStatus.SUCCEEDED))
    store.save_run(_record("b", RunStatus.FAILED))
    assert len(store.list_runs()) == 2
    assert [r.run_id for r in store.list_runs(status=RunStatus.FAILED)] == ["b"]


def test_missing_run_returns_none(tmp_path: Path) -> None:
    assert Store(tmp_path / "db.sqlite3").get_run("nope") is None


def test_notes_are_namespaced(tmp_path: Path) -> None:
    store = Store(tmp_path / "db.sqlite3")
    store.add_note("acme prefers metric units", namespace="client-acme")
    store.add_note("other tenant note", namespace="client-other")
    notes = store.recent_notes(namespace="client-acme")
    assert notes == ["acme prefers metric units"]


def test_notes_are_newest_first(tmp_path: Path) -> None:
    store = Store(tmp_path / "db.sqlite3")
    store.add_note("first")
    store.add_note("second")
    assert store.recent_notes(limit=2) == ["second", "first"]
