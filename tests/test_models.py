"""Domain model tests."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from llmteam.models import Citation, Finding, ResearchBrief, ResearchReport, ReviewVerdict


def test_brief_rejects_short_topic() -> None:
    with pytest.raises(ValidationError):
        ResearchBrief(topic="ab")


def test_brief_rejects_non_http_urls() -> None:
    with pytest.raises(ValidationError):
        ResearchBrief(topic="valid topic", urls=["ftp://example.org/file"])


def test_brief_slug_is_stable_and_slugged() -> None:
    brief = ResearchBrief(topic="EU AI Act: obligations for vendors!")
    assert brief.slug.startswith("eu-ai-act-obligations-for-vendors-")
    assert brief.slug == ResearchBrief(topic="EU AI Act: obligations for vendors!").slug


def test_brief_forbids_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        ResearchBrief(topic="valid topic", unexpected="x")  # type: ignore[call-arg]


def test_report_markdown_rendering() -> None:
    report = ResearchReport(
        title="Title",
        executive_summary="A sufficiently long executive summary for the validation layer to accept.",
        key_findings=[
            Finding(claim="A claim", evidence="Because", confidence=0.9, citation_urls=["https://a.example"])
        ],
        risks=["A risk"],
        next_steps=["A step"],
        citations=[Citation(title="Source", url="https://a.example")],
    )
    markdown = report.to_markdown()
    assert markdown.startswith("# Title")
    assert "## Key findings" in markdown
    assert "https://a.example" in markdown


def test_report_prefers_explicit_markdown() -> None:
    report = ResearchReport(
        title="Title",
        executive_summary="A sufficiently long executive summary for the validation layer to accept.",
        markdown="# Custom\n\nBody",
    )
    assert report.to_markdown() == "# Custom\n\nBody"


def test_review_verdict_bounds() -> None:
    with pytest.raises(ValidationError):
        ReviewVerdict(quality_score=11)
