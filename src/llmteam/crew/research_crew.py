"""Assembly and execution of the research crew.

``run_research`` is the single entry point used by the CLI, the HTTP API and the tests. It owns
the whole lifecycle: guardrail the input, build the crew, execute it, validate the output,
persist the run and write the artefacts.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from llmteam.config import Settings, get_settings
from llmteam.crew.agents import TOOLSETS, build_agents
from llmteam.crew.tasks import build_tasks
from llmteam.env import bootstrap_environment
from llmteam.errors import ConfigurationError, LLMTeamError
from llmteam.guardrails import screen_input, validate_report
from llmteam.llm import build_llm
from llmteam.logging import bind_run, get_logger
from llmteam.memory import Store
from llmteam.models import (
    ResearchBrief,
    ResearchReport,
    ReviewVerdict,
    RunMetrics,
    RunRecord,
    RunStatus,
    utc_now,
)
from llmteam.observability import METRICS, span
from llmteam.retrieval import KnowledgeIndex
from llmteam.tools.registry import build_tools

log = get_logger(__name__)

# Rough USD per 1K tokens, used only for the cost estimate in run metrics.
PRICE_PER_1K: dict[str, tuple[float, float]] = {
    "gpt-4o-mini": (0.00015, 0.0006),
    "gpt-4o": (0.0025, 0.01),
    "gpt-4.1": (0.002, 0.008),
    "claude-3-5-sonnet": (0.003, 0.015),
    "claude-sonnet-4": (0.003, 0.015),
    "llama": (0.0, 0.0),
}


@dataclass(slots=True)
class CrewBundle:
    """The built crew plus the pieces needed for introspection and testing."""

    crew: Any
    agents: dict[str, Any]
    tasks: list[Any]
    inputs: dict[str, Any] = field(default_factory=dict)


def build_knowledge_index(settings: Settings) -> KnowledgeIndex:
    index = KnowledgeIndex()
    if settings.knowledge_dir is not None:
        index.add_directory(settings.knowledge_dir)
    return index


def build_research_crew(
    settings: Settings,
    brief: ResearchBrief,
    *,
    store: Store | None = None,
    index: KnowledgeIndex | None = None,
    llm: Any | None = None,
) -> CrewBundle:
    """Construct the five-agent crew for ``brief`` without executing it."""
    from crewai import Crew, Process

    bootstrap_environment(settings.base_dir, telemetry=settings.telemetry_enabled)
    model = llm or build_llm(settings)
    knowledge = index if index is not None else build_knowledge_index(settings)
    if store is None:
        store = Store(settings.runs_dir / "llmteam.sqlite3")  # type: ignore[operator]

    tools = {
        agent_key: build_tools(names, settings, store=store, index=knowledge)
        for agent_key, names in TOOLSETS.items()
    }
    agents = build_agents(settings, llm=model, tools=tools, language=brief.language)
    tasks = build_tasks(
        agents,
        brief,
        require_citations=settings.require_citations,
        min_coverage=settings.min_citation_coverage,
    )

    crew = Crew(
        agents=list(agents.values()),
        tasks=tasks,
        process=Process.sequential,
        verbose=False,
        memory=False,  # deterministic; long-term memory lives in our own Store
        cache=True,
        max_rpm=settings.max_rpm,
        planning=False,
    )

    inputs = {
        "topic": brief.topic,
        "audience": brief.audience,
        "language": brief.language,
        "max_sources": brief.max_sources,
        "must_include": ", ".join(brief.must_include) or "none specified",
        "urls": ", ".join(brief.urls) or "none",
    }
    return CrewBundle(crew=crew, agents=agents, tasks=tasks, inputs=inputs)


def _estimate_cost(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    key = next((k for k in PRICE_PER_1K if k in model), None)
    if key is None:
        return 0.0
    input_price, output_price = PRICE_PER_1K[key]
    return round((prompt_tokens / 1000) * input_price + (completion_tokens / 1000) * output_price, 6)


def _token_totals(result: Any, crew: Any) -> tuple[int, int]:
    """Read token usage defensively across CrewAI versions."""
    for source in (getattr(result, "token_usage", None), getattr(crew, "usage_metrics", None)):
        if source is None:
            continue
        prompt = int(getattr(source, "prompt_tokens", 0) or 0)
        completion = int(getattr(source, "completion_tokens", 0) or 0)
        if prompt or completion:
            return prompt, completion
    return 0, 0


def extract_report(result: Any) -> ResearchReport | None:
    """Pull the structured report out of a ``CrewOutput``."""
    candidate = getattr(result, "pydantic", None)
    if isinstance(candidate, ResearchReport):
        return candidate
    if isinstance(candidate, dict):
        try:
            return ResearchReport.model_validate(candidate)
        except ValueError:
            pass

    for task_output in reversed(getattr(result, "tasks_output", []) or []):
        pydantic_output = getattr(task_output, "pydantic", None)
        if isinstance(pydantic_output, ResearchReport):
            return pydantic_output
        if isinstance(pydantic_output, dict):
            try:
                return ResearchReport.model_validate(pydantic_output)
            except ValueError:
                continue

    raw = getattr(result, "raw", "") or ""
    start, end = raw.find("{"), raw.rfind("}")
    if start != -1 and end > start:
        try:
            return ResearchReport.model_validate(json.loads(raw[start : end + 1]))
        except (ValueError, TypeError):
            return None
    return None


def extract_review(result: Any) -> ReviewVerdict | None:
    for task_output in reversed(getattr(result, "tasks_output", []) or []):
        candidate = getattr(task_output, "pydantic", None)
        if isinstance(candidate, ReviewVerdict):
            return candidate
        if isinstance(candidate, dict):
            try:
                return ReviewVerdict.model_validate(candidate)
            except ValueError:
                continue
    return None


def _write_artifacts(settings: Settings, record: RunRecord) -> None:
    """Persist the Markdown report and the JSON record next to each other."""
    run_dir = settings.runs_dir / record.run_id  # type: ignore[operator]
    run_dir.mkdir(parents=True, exist_ok=True)
    if record.report is not None:
        markdown_path = run_dir / "report.md"
        markdown_path.write_text(record.report.to_markdown(), encoding="utf-8")
        record.artifacts["report_markdown"] = str(markdown_path)
    record_path = run_dir / "run.json"
    record_path.write_text(record.model_dump_json(indent=2), encoding="utf-8")
    record.artifacts["run_json"] = str(record_path)


def run_research(
    brief: ResearchBrief,
    settings: Settings | None = None,
    *,
    dry_run: bool = False,
    store: Store | None = None,
    run_id: str | None = None,
) -> RunRecord:
    """Run the full pipeline for ``brief`` and return the persisted record.

    Args:
        brief: validated research request.
        settings: optional settings override (tests, multi-tenant services).
        dry_run: build and validate the crew without calling the model provider.
        store: optional store override.
        run_id: pre-assigned identifier (the API assigns one before queueing).

    Returns:
        The :class:`RunRecord`, with ``status`` set to ``succeeded``, ``failed`` or ``rejected``.
    """
    settings = settings or get_settings()
    settings.ensure_directories()
    bootstrap_environment(settings.base_dir, telemetry=settings.telemetry_enabled)

    run_id = run_id or f"{brief.slug}-{int(time.time())}"
    bind_run(run_id)
    record = RunRecord(run_id=run_id, brief=brief, status=RunStatus.RUNNING)
    record.metrics = RunMetrics(started_at=utc_now())

    screening = screen_input(
        f"{brief.topic}\n{brief.audience}\n" + "\n".join(brief.must_include + brief.urls),
        max_chars=settings.max_input_chars,
        block_injection=settings.block_prompt_injection,
    )
    record.guardrail_notes.extend(screening.notes)
    if not screening.passed:
        record.status = RunStatus.REJECTED
        record.error = "Input rejected: " + "; ".join(screening.violations)
        record.metrics.finished_at = utc_now()
        log.warning("run.rejected", reasons=screening.violations)
        _persist(settings, store, record)
        return record

    try:
        bundle = build_research_crew(settings, brief, store=store)
        record.guardrail_notes.append(
            f"crew ready: {len(bundle.agents)} agents, {len(bundle.tasks)} tasks, "
            f"{sum(len(t) for t in (TOOLSETS.values()))} tool bindings"
        )

        if dry_run:
            record.status = RunStatus.QUEUED
            record.metrics.finished_at = utc_now()
            record.guardrail_notes.append("dry-run: provider not called")
            _persist(settings, store, record)
            return record

        settings.validate_for_run()
        with span("crew.kickoff", topic=brief.topic, model=settings.llm_model):
            result = bundle.crew.kickoff(inputs=bundle.inputs)
    except ConfigurationError as exc:
        record.status = RunStatus.FAILED
        record.error = str(exc)
        record.metrics.finished_at = utc_now()
        _persist(settings, store, record)
        return record
    except Exception as exc:
        record.status = RunStatus.FAILED
        record.error = f"{type(exc).__name__}: {exc}"
        record.metrics.finished_at = utc_now()
        record.metrics.duration_ms = int((utc_now() - record.metrics.started_at).total_seconds() * 1000)
        log.error("run.failed", error=record.error)
        _persist(settings, store, record)
        return record

    report = extract_report(result)
    review = extract_review(result)

    if report is None:
        record.status = RunStatus.FAILED
        record.error = "The crew finished without a structured ResearchReport."
        record.metrics.finished_at = utc_now()
        _persist(settings, store, record)
        return record

    if review is not None:
        if review.final_markdown.strip():
            report.markdown = review.final_markdown
        record.guardrail_notes.extend(f"editor: {issue}" for issue in review.issues[:5])
        record.guardrail_notes.append(f"editor quality score: {review.quality_score:.1f}/10")
        if not review.approved:
            record.guardrail_notes.append("editor verdict: changes recommended")

    verdict = validate_report(
        report,
        brief,
        min_coverage=settings.min_citation_coverage,
        require_citations=settings.require_citations,
    )
    record.guardrail_notes.extend(verdict.notes)

    prompt_tokens, completion_tokens = _token_totals(result, bundle.crew)
    record.metrics.input_tokens = prompt_tokens
    record.metrics.output_tokens = completion_tokens
    record.metrics.estimated_cost_usd = _estimate_cost(settings.llm_model, prompt_tokens, completion_tokens)
    record.metrics.finished_at = utc_now()
    record.metrics.duration_ms = int((record.metrics.finished_at - record.metrics.started_at).total_seconds() * 1000)
    record.report = report

    if verdict.passed:
        record.status = RunStatus.SUCCEEDED
    else:
        record.status = RunStatus.FAILED
        record.error = "Output rejected: " + "; ".join(verdict.violations)

    METRICS.incr("llmteam_runs_total", status=str(record.status))
    METRICS.observe("llmteam_run_duration_ms", record.metrics.duration_ms)
    _persist(settings, store, record)
    return record


def _persist(settings: Settings, store: Store | None, record: RunRecord) -> None:
    try:
        _write_artifacts(settings, record)
    except OSError as exc:  # pragma: no cover - disk full / permissions
        log.warning("artifacts.write_failed", error=str(exc))
    try:
        (store or Store(settings.runs_dir / "llmteam.sqlite3")).save_run(record)  # type: ignore[operator]
    except Exception as exc:
        log.warning("store.save_failed", error=str(exc))


def load_report(path: Path) -> str:
    """Read a report Markdown file from disk (used by the CLI ``show`` command)."""
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        raise LLMTeamError(f"cannot read report: {exc}") from exc
