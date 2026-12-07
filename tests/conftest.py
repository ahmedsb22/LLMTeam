"""Shared fixtures.

Every test runs against a temporary project root: no test writes to the repository, and no test
calls a model provider or the network.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from llmteam.config import Settings
from llmteam.models import Citation, Finding, ResearchBrief, ResearchReport


@pytest.fixture()
def settings(tmp_path: Path) -> Settings:
    """Isolated settings rooted in ``tmp_path``."""
    return Settings(
        base_dir=tmp_path,
        llm_api_key="sk-test-not-a-real-key",
        llm_base_url="http://127.0.0.1:9/v1",
        search_provider="duckduckgo",
        log_json=False,
        browser_enabled=True,
        rate_limit_per_minute=0,
    )


@pytest.fixture()
def brief() -> ResearchBrief:
    return ResearchBrief(
        topic="EU AI Act obligations for LLM vendors",
        audience="compliance leads",
        must_include=["transparency"],
    )


@pytest.fixture()
def good_report() -> ResearchReport:
    return ResearchReport(
        title="EU AI Act obligations for LLM vendors",
        executive_summary=(
            "General-purpose model providers must publish a technical summary, honour the "
            "transparency obligations in Article 53 and keep a documented risk-management process. "
            "Vendors that only integrate models inherit narrower duties, mostly disclosure and "
            "human oversight. The practical deadline for most obligations is August 2026, so "
            "compliance work must start now to leave time for evaluation and documentation. "
            "Three duties carry most of the implementation cost: training-data summaries, "
            "copyright policy and the evaluation report attached to the technical file. "
            "Teams that already maintain a model card are roughly 60 percent of the way there, "
            "while teams without one should budget eight to twelve weeks of engineering work."
        ),
        key_findings=[
            Finding(
                claim="Article 53 requires a public summary of training data",
                evidence="The Act lists a detailed training-content summary among provider duties.",
                confidence=0.85,
                citation_urls=["https://example.org/ai-act-53"],
            ),
            Finding(
                claim="Deployers must disclose AI-generated content",
                evidence="Article 50 sets transparency duties for synthetic content.",
                confidence=0.8,
                citation_urls=["https://example.org/ai-act-50"],
            ),
            Finding(
                claim="Penalties reach 3 percent of global turnover",
                evidence="Article 99 sets tiered fines for the most serious infringements.",
                confidence=0.7,
                citation_urls=["https://example.org/ai-act-99"],
            ),
        ],
        risks=["Guidance from the AI Office is still evolving"],
        next_steps=["Map obligations to product surfaces", "Start a technical documentation pack"],
        citations=[
            Citation(title="AI Act Article 53", url="https://example.org/ai-act-53"),
            Citation(title="AI Act Article 50", url="https://example.org/ai-act-50"),
            Citation(title="AI Act Article 99", url="https://example.org/ai-act-99"),
        ],
        markdown="",
    )
