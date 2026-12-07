"""Deterministic rubrics for report quality.

LLM-as-a-judge is useful but not reproducible; these rubrics are. They encode the checks a
reviewer performs by hand — grounding, structure, specificity, brevity — so CI can catch a
regression in prompts or tools without calling a provider.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from llmteam.guardrails import citation_coverage
from llmteam.models import ResearchReport

HEDGES = ("might", "could", "possibly", "perhaps", "some say", "it is believed")
NUMERIC = re.compile(r"\b\d+(?:[.,]\d+)?%?\b")


@dataclass(slots=True)
class RubricScore:
    """Per-dimension scores (0-10) plus the weighted total."""

    grounding: float = 0.0
    structure: float = 0.0
    specificity: float = 0.0
    concision: float = 0.0
    total: float = 0.0
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "grounding": round(self.grounding, 2),
            "structure": round(self.structure, 2),
            "specificity": round(self.specificity, 2),
            "concision": round(self.concision, 2),
            "total": round(self.total, 2),
            "notes": self.notes,
        }


def score_report(report: ResearchReport) -> RubricScore:
    """Score a report on four deterministic dimensions."""
    score = RubricScore()

    # Grounding: citation coverage and whether cited URLs appear in the source list.
    coverage = citation_coverage(report)
    known_urls = {c.url for c in report.citations}
    dangling = [
        url for finding in report.key_findings for url in finding.citation_urls if url not in known_urls
    ]
    score.grounding = max(0.0, coverage * 10 - min(len(dangling) * 1.5, 5))
    if dangling:
        score.notes.append(f"{len(dangling)} citation URL(s) not present in the source list")

    # Structure: the sections a decision maker expects.
    structure = 0.0
    if report.title.strip():
        structure += 2
    if len(report.executive_summary.split()) >= 60:
        structure += 3
    if len(report.key_findings) >= 3:
        structure += 2
    if report.risks:
        structure += 1.5
    if report.next_steps:
        structure += 1.5
    score.structure = min(structure, 10.0)

    # Specificity: numbers, dates and named entities rather than adjectives.
    body = report.to_markdown()
    numeric_hits = len(NUMERIC.findall(body))
    hedge_hits = sum(body.lower().count(hedge) for hedge in HEDGES)
    score.specificity = max(0.0, min(10.0, numeric_hits * 0.8 - hedge_hits * 1.2))
    if hedge_hits > 3:
        score.notes.append(f"{hedge_hits} hedging phrases weaken the report")

    # Concision: 200-1200 words is the sweet spot for an executive brief.
    words = len(body.split())
    if words == 0:
        score.concision = 0.0
    elif words < 150:
        score.concision = 4.0
        score.notes.append("report is very short")
    elif words <= 1200:
        score.concision = 10.0
    else:
        score.concision = max(3.0, 10 - (words - 1200) / 400)
        score.notes.append("report is longer than an executive brief")

    score.total = round(
        score.grounding * 0.4 + score.structure * 0.25 + score.specificity * 0.2 + score.concision * 0.15,
        2,
    )
    return score
