"""Evaluation harness.

Two modes:

* **offline** (default) — scores saved reports against the rubric; runs in CI with no keys.
* **live** — executes the crew for each golden case and scores the result (costs tokens).

The golden set is intentionally small and versioned in the repository: it is a regression gate,
not a benchmark.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from llmteam.config import Settings, get_settings
from llmteam.eval.rubric import RubricScore, score_report
from llmteam.logging import get_logger
from llmteam.models import Citation, ResearchReport

log = get_logger(__name__)

GOLDEN_CASES: list[dict[str, str]] = [
    {
        "id": "ai-act-vendors",
        "topic": "EU AI Act obligations for LLM vendors",
        "audience": "compliance leads",
        "language": "en",
    },
    {
        "id": "agent-observability",
        "topic": "Observability patterns for LLM agents in production",
        "audience": "platform engineers",
        "language": "en",
    },
    {
        "id": "rag-cost",
        "topic": "Cost drivers of retrieval-augmented generation at scale",
        "audience": "engineering managers",
        "language": "en",
    },
]


@dataclass(slots=True)
class EvalResult:
    """Outcome for a single case."""

    case_id: str
    score: RubricScore | None = None
    passed: bool = False
    error: str | None = None
    details: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "passed": self.passed,
            "score": self.score.as_dict() if self.score else None,
            "error": self.error,
            "details": self.details,
        }


def evaluate_report(report: ResearchReport, *, threshold: float = 6.5) -> EvalResult:
    """Score a single report against the rubric."""
    score = score_report(report)
    return EvalResult(
        case_id=report.title[:60] or "report",
        score=score,
        passed=score.total >= threshold,
        details={"threshold": threshold, "words": len(report.to_markdown().split())},
    )


def run_evaluation(
    *,
    reports_dir: Path | None = None,
    settings: Settings | None = None,
    live: bool = False,
    threshold: float = 6.5,
    limit: int | None = None,
) -> dict[str, Any]:
    """Evaluate stored reports (offline) or generate and evaluate them (live)."""
    settings = settings or get_settings()
    results: list[EvalResult] = []

    if live:
        from llmteam.crew.research_crew import run_research
        from llmteam.models import ResearchBrief

        for case in GOLDEN_CASES[: limit or len(GOLDEN_CASES)]:
            record = run_research(
                ResearchBrief(
                    topic=case["topic"],
                    audience=case["audience"],
                    language=case["language"],
                ),
                settings,
            )
            if record.report is None:
                results.append(EvalResult(case_id=case["id"], error=record.error or "no report"))
                continue
            outcome = evaluate_report(record.report, threshold=threshold)
            outcome.case_id = case["id"]
            results.append(outcome)
    else:
        directory = reports_dir or settings.runs
        files = sorted(Path(directory).glob("*/report.md"))[: limit or 50]
        if not files:
            log.warning("eval.no_reports", directory=str(directory))
        for path in files:
            try:
                report = _report_from_markdown(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                results.append(EvalResult(case_id=path.parent.name, error=str(exc)))
                continue
            outcome = evaluate_report(report, threshold=threshold)
            outcome.case_id = path.parent.name
            results.append(outcome)

    scored = [r.score.total for r in results if r.score is not None]
    summary = {
        "cases": len(results),
        "passed": sum(1 for r in results if r.passed),
        "mean_score": round(sum(scored) / len(scored), 2) if scored else 0.0,
        "threshold": threshold,
        "results": [r.as_dict() for r in results],
    }
    return summary


def _report_from_markdown(markdown: str) -> ResearchReport:
    """Rebuild a minimal report from a Markdown file (offline scoring)."""
    title = markdown.splitlines()[0].lstrip("# ").strip() if markdown else "untitled"
    summary_start = markdown.find("## Executive summary")
    summary = markdown[summary_start : summary_start + 1200] if summary_start != -1 else markdown[:600]
    urls = sorted(set(re.findall(r"https?://[^\s\)\]]+", markdown)))
    return ResearchReport(
        title=title or "untitled",
        executive_summary=summary or "no summary",
        key_findings=[],
        citations=[Citation(title=url, url=url) for url in urls[:10]],
        markdown=markdown,
    )


def save_report(summary: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
