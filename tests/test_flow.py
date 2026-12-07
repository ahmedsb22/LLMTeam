"""Flow pipeline tests.

``run_research`` is stubbed, so the Flow's routing logic is exercised without a provider.
"""

from __future__ import annotations

from llmteam.config import Settings
from llmteam.crew import flow as flow_module
from llmteam.crew.flow import ResearchFlow
from llmteam.models import ResearchBrief, ResearchReport, RunRecord, RunStatus


def _record(brief: ResearchBrief, report: ResearchReport, status: RunStatus) -> RunRecord:
    return RunRecord(
        run_id=f"run-{status.value}",
        brief=brief,
        status=status,
        report=report if status is RunStatus.SUCCEEDED else None,
        error=None if status is RunStatus.SUCCEEDED else "citation coverage too low",
        guardrail_notes=["stub"],
    )


def test_flow_builds(settings: Settings) -> None:
    flow = ResearchFlow.build(settings)
    assert hasattr(flow, "kickoff")
    assert flow.state.topic == ""


def test_flow_publishes_report(
    monkeypatch, settings: Settings, good_report: ResearchReport
) -> None:
    def fake_run(brief, _settings=None, **kwargs):
        return _record(brief, good_report, RunStatus.SUCCEEDED)

    monkeypatch.setattr(flow_module, "run_research", fake_run)

    flow = ResearchFlow.build(settings)
    flow.state.topic = "EU AI Act obligations for LLM vendors"
    flow.kickoff()

    assert flow.state.status == "succeeded"
    assert flow.state.attempts == 0
    assert flow.state.final_path.endswith("final.md")


def test_flow_revises_once_then_publishes(
    monkeypatch, settings: Settings, good_report: ResearchReport
) -> None:
    calls = {"n": 0}

    def fake_run(brief, _settings=None, **kwargs):
        calls["n"] += 1
        status = RunStatus.FAILED if calls["n"] == 1 else RunStatus.SUCCEEDED
        return _record(brief, good_report, status)

    monkeypatch.setattr(flow_module, "run_research", fake_run)

    flow = ResearchFlow.build(settings)
    flow.state.topic = "EU AI Act obligations for LLM vendors"
    flow.kickoff()

    assert calls["n"] == 2
    assert flow.state.attempts == 1
    assert flow.state.status == "succeeded"


def test_flow_rejects_empty_topic(settings: Settings) -> None:
    flow = ResearchFlow.build(settings)
    flow.state.topic = ""
    try:
        flow.kickoff()
    except Exception as exc:
        assert "topic" in str(exc).lower()
    else:  # pragma: no cover - the intake step must fail
        raise AssertionError("an empty topic should not start a flow")
