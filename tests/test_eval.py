"""Rubric and harness tests."""

from __future__ import annotations

from pathlib import Path

from llmteam.config import Settings
from llmteam.eval.harness import evaluate_report, run_evaluation
from llmteam.eval.rubric import score_report
from llmteam.models import ResearchReport


def test_good_report_scores_well(good_report: ResearchReport) -> None:
    score = score_report(good_report)
    assert score.grounding >= 8
    assert score.structure >= 7
    assert score.total > 6


def test_uncited_report_scores_poorly(good_report: ResearchReport) -> None:
    for finding in good_report.key_findings:
        finding.citation_urls = []
    score = score_report(good_report)
    assert score.grounding == 0


def test_dangling_citations_are_penalised(good_report: ResearchReport) -> None:
    good_report.key_findings[0].citation_urls = ["https://not-in-sources.example"]
    score = score_report(good_report)
    assert any("not present" in note for note in score.notes)


def test_evaluate_report_threshold(good_report: ResearchReport) -> None:
    score = score_report(good_report).total
    assert score > 5
    assert evaluate_report(good_report, threshold=score - 0.5).passed
    assert not evaluate_report(good_report, threshold=10.01).passed


def test_offline_evaluation_reads_saved_reports(tmp_path: Path, settings: Settings) -> None:
    run_dir = settings.runs / "run-1"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "report.md").write_text(
        "# Test report\n\n## Executive summary\n\n"
        + "We found 12 sources and 3 obligations. " * 30
        + "\n\nSee https://example.org/a and https://example.org/b\n",
        encoding="utf-8",
    )
    summary = run_evaluation(settings=settings, live=False)
    assert summary["cases"] == 1
    assert summary["results"][0]["case_id"] == "run-1"


def test_empty_corpus_reports_zero_cases(settings: Settings) -> None:
    summary = run_evaluation(settings=settings, live=False)
    assert summary["cases"] == 0
    assert summary["mean_score"] == 0.0
