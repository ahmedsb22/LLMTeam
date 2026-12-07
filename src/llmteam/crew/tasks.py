"""Task definitions and the citation guardrail.

Tasks are the unit of work: each one has a description that interpolates the brief, an explicit
expected output, and an optional pydantic model so the LLM is forced into a schema instead of
free text. The final task carries a deterministic guardrail, so a report with weak citations is
rejected and retried rather than silently returned.
"""

from __future__ import annotations

import json
from typing import Any

from llmteam.guardrails import citation_coverage, validate_report
from llmteam.logging import get_logger
from llmteam.models import ResearchBrief, ResearchReport, ReviewVerdict

log = get_logger(__name__)


def _plan_description() -> str:
    return (
        "Brief: {topic}\n"
        "Audience: {audience}\n"
        "Language: {language}\n"
        "Maximum sources: {max_sources}\n"
        "Must cover: {must_include}\n\n"
        "Produce a research plan with:\n"
        "1. The single question this report must answer.\n"
        "2. 3-6 sub-questions, each answerable with public evidence.\n"
        "3. 2-4 precise search queries per sub-question (include year, jurisdiction, vendor names).\n"
        "4. The evidence type that would settle each sub-question.\n"
        "5. What would falsify the leading hypothesis.\n"
        "Return Markdown only, no preamble."
    )


def _research_description() -> str:
    return (
        "Execute the plan below for the brief '{topic}'.\n\n"
        "For every sub-question: run web_search, then open the most authoritative result with "
        "fetch_page (static pages) or browse_page (JavaScript apps, dashboards).\n"
        "Record, for each source: title, URL, publication date if visible, and a 1-3 sentence "
        "quotation or paraphrase that answers the sub-question.\n"
        "Never state a fact you did not read. If a page fails, try one alternative and then move on.\n"
        "Return a numbered evidence log in Markdown: one block per source, with the URL first."
    )


def _analysis_description() -> str:
    return (
        "Using the evidence log, produce the findings for '{topic}'.\n\n"
        "For each finding: a one-sentence claim, the supporting evidence, the exact source URL(s), "
        "and a confidence between 0 and 1.\n"
        "Rules: merge duplicates, name contradictions explicitly, drop any claim without a URL, and "
        "never exceed {max_sources} sources.\n"
        "Return Markdown with one section per finding."
    )


def _write_description() -> str:
    return (
        "Write the final report for '{topic}' in language '{language}', for {audience}.\n\n"
        "Structure: answer-first executive summary (120-200 words), 3-7 key findings with "
        "confidence and citations, risks and open questions, then recommended next steps.\n"
        "Every finding must carry at least one citation URL. Use the requested language for all "
        "prose. Include the full report in the markdown field."
    )


def _review_description() -> str:
    return (
        "Review the draft report about '{topic}' as a compliance editor.\n\n"
        "Check: (a) every key finding has a citation URL that appears in the sources, "
        "(b) no claim is stronger than its evidence, (c) the executive summary answers the question, "
        "(d) the language matches '{language}', (e) requested topics are covered: {must_include}.\n"
        "Set approved=true only if citation coverage is at least 60%. Otherwise list concrete "
        "issues and put a corrected full report in final_markdown."
    )


def build_tasks(
    agents: dict[str, Any],
    brief: ResearchBrief,
    *,
    require_citations: bool = True,
    min_coverage: float = 0.6,
) -> list[Any]:
    """Build the five-task pipeline for ``brief``."""
    from crewai import Task

    plan_task = Task(
        description=_plan_description(),
        expected_output=(
            "A Markdown research plan with the core question, 3-6 sub-questions, search queries "
            "and falsification criteria."
        ),
        agent=agents["planner"],
    )

    research_task = Task(
        description=_research_description(),
        expected_output=(
            "A Markdown evidence log: one block per source with URL, date, and the passage that "
            "answers the sub-question."
        ),
        agent=agents["researcher"],
        context=[plan_task],
    )

    analysis_task = Task(
        description=_analysis_description(),
        expected_output=(
            "A Markdown findings list where each finding states a claim, its evidence, the source "
            "URL(s) and a confidence score."
        ),
        agent=agents["analyst"],
        context=[plan_task, research_task],
    )

    write_task = Task(
        description=_write_description(),
        expected_output=(
            "A complete report with executive summary, key findings (each with a URL and "
            "confidence), risks and next steps, plus the same content in the markdown field."
        ),
        agent=agents["writer"],
        context=[plan_task, research_task, analysis_task],
        output_pydantic=ResearchReport,
        guardrail=make_report_guardrail(
            brief, require_citations=require_citations, min_coverage=min_coverage
        ),
        guardrail_max_retries=2,
    )

    review_task = Task(
        description=_review_description(),
        expected_output=(
            "A verdict object: approved flag, quality score out of 10, concrete issues, strengths, "
            "and the corrected full report when changes are required."
        ),
        agent=agents["editor"],
        context=[write_task],
        output_pydantic=ReviewVerdict,
    )

    return [plan_task, research_task, analysis_task, write_task, review_task]


def make_report_guardrail(
    brief: ResearchBrief,
    *,
    require_citations: bool = True,
    min_coverage: float = 0.6,
) -> Any:
    """Build the deterministic guardrail attached to the writing task."""

    # NOTE: the return annotation is intentionally omitted. CrewAI validates it against
    # ``Tuple[bool, Any]`` at runtime, and this module uses ``from __future__ import
    # annotations`` (PEP 563), which would hand it a string instead of a real type.
    def _guardrail(output: Any):  # type: ignore[no-untyped-def]
        report = _coerce_report(output)
        if report is None:
            return False, (
                "Output is not a valid ResearchReport. Return JSON matching the schema: title, "
                "executive_summary, key_findings[], risks[], next_steps[], citations[], markdown."
            )
        verdict = validate_report(
            report,
            brief,
            min_coverage=min_coverage,
            require_citations=require_citations,
        )
        if not verdict.passed:
            return False, "Report rejected by guardrail: " + "; ".join(verdict.violations)
        log.info("guardrail.passed", coverage=citation_coverage(report), notes=verdict.notes)
        return True, report.model_dump()

    return _guardrail


def _coerce_report(output: Any) -> ResearchReport | None:
    """Extract a :class:`ResearchReport` from a CrewAI TaskOutput (or a plain dict)."""
    candidate = getattr(output, "pydantic", None)
    if isinstance(candidate, ResearchReport):
        return candidate
    if isinstance(candidate, dict):
        try:
            return ResearchReport.model_validate(candidate)
        except ValueError:
            return None

    raw = getattr(output, "raw", None) or (output if isinstance(output, str) else None)
    if not raw:
        return None
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        return ResearchReport.model_validate(json.loads(raw[start : end + 1]))
    except (ValueError, TypeError):
        return None
