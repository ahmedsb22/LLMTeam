"""Typed domain models shared by the CLI, the API and the crews.

Everything that crosses a process boundary (HTTP, JSON logs, persisted run records) is a
pydantic model defined here, which keeps the contracts explicit and documented in the
OpenAPI schema.
"""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_TOPIC_LENGTH = 500


def utc_now() -> datetime:
    """Timezone-aware UTC timestamp (never use naive datetimes in persisted records)."""
    return datetime.now(tz=UTC)


def _slugify(value: str, *, max_length: int = 48) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return (slug or "run")[:max_length].strip("-")


class RunStatus(StrEnum):
    """Lifecycle of a research run."""

    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    REJECTED = "rejected"


class Depth(StrEnum):
    """How much effort the crew should spend on a brief."""

    FAST = "fast"
    STANDARD = "standard"
    DEEP = "deep"


class ResearchBrief(BaseModel):
    """The validated input to a run."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    topic: str = Field(..., min_length=3, max_length=MAX_TOPIC_LENGTH, examples=["EU AI Act obligations for LLM vendors"])
    audience: str = Field(default="technical decision makers", max_length=200)
    depth: Depth = Depth.STANDARD
    language: str = Field(default="en", max_length=12)
    max_sources: int = Field(default=6, ge=1, le=20)
    must_include: list[str] = Field(default_factory=list, max_length=10)
    urls: list[str] = Field(
        default_factory=list,
        max_length=10,
        description="Optional seed URLs the browser agent must inspect directly.",
    )

    @field_validator("urls")
    @classmethod
    def _validate_urls(cls, value: list[str]) -> list[str]:
        for url in value:
            if not re.match(r"^https?://", url):
                raise ValueError(f"URL must start with http:// or https://: {url!r}")
        return value

    @property
    def slug(self) -> str:
        digest = hashlib.sha256(self.model_dump_json().encode()).hexdigest()[:8]
        return f"{_slugify(self.topic)}-{digest}"


class Citation(BaseModel):
    """A single evidence-backed source."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., max_length=300)
    url: str = Field(..., max_length=2048)
    snippet: str = Field(default="", max_length=2000)
    retrieved_at: datetime = Field(default_factory=utc_now)
    tool: str = Field(default="unknown", max_length=64)


class Finding(BaseModel):
    """A claim extracted from sources, with the citations that support it."""

    model_config = ConfigDict(extra="forbid")

    claim: str = Field(..., min_length=5, max_length=1000)
    evidence: str = Field(default="", max_length=3000)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    citation_urls: list[str] = Field(default_factory=list, max_length=10)


class ResearchReport(BaseModel):
    """The structured deliverable produced by the crew."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=3, max_length=200)
    executive_summary: str = Field(..., min_length=20)
    key_findings: list[Finding] = Field(default_factory=list, max_length=25)
    risks: list[str] = Field(default_factory=list, max_length=15)
    next_steps: list[str] = Field(default_factory=list, max_length=15)
    citations: list[Citation] = Field(default_factory=list, max_length=40)
    markdown: str = Field(default="", description="Full rendered report in Markdown.")

    def to_markdown(self) -> str:
        """Render the report as standalone Markdown (used when the model omits it)."""
        if self.markdown.strip():
            return self.markdown
        lines = [f"# {self.title}", "", "## Executive summary", "", self.executive_summary, ""]
        if self.key_findings:
            lines += ["## Key findings", ""]
            for index, finding in enumerate(self.key_findings, start=1):
                sources = ", ".join(finding.citation_urls) or "no source"
                lines.append(
                    f"{index}. **{finding.claim}** "
                    f"(confidence {finding.confidence:.0%} — {sources})"
                )
                if finding.evidence:
                    lines.append(f"   - {finding.evidence}")
            lines.append("")
        if self.risks:
            lines += ["## Risks", ""] + [f"- {risk}" for risk in self.risks] + [""]
        if self.next_steps:
            lines += ["## Next steps", ""] + [f"- {step}" for step in self.next_steps] + [""]
        if self.citations:
            lines += ["## Sources", ""]
            lines += [f"- [{c.title}]({c.url})" for c in self.citations]
            lines.append("")
        return "\n".join(lines)


class ReviewVerdict(BaseModel):
    """Editorial review produced by the quality-assurance agent."""

    model_config = ConfigDict(extra="forbid")

    approved: bool = Field(default=True, description="True when the report can ship as-is.")
    quality_score: float = Field(default=7.0, ge=0.0, le=10.0)
    issues: list[str] = Field(default_factory=list, max_length=15)
    strengths: list[str] = Field(default_factory=list, max_length=15)
    final_markdown: str = Field(default="", description="Revised report, if changes were needed.")


class ToolResult(BaseModel):
    """Normalised return value for every tool in the registry."""

    model_config = ConfigDict(extra="forbid")

    tool: str
    ok: bool = True
    summary: str = ""
    data: dict[str, Any] = Field(default_factory=dict)
    citations: list[Citation] = Field(default_factory=list)
    duration_ms: int = 0
    error: str | None = None


class RunMetrics(BaseModel):
    """Operational metrics attached to every run."""

    model_config = ConfigDict(extra="forbid")

    started_at: datetime = Field(default_factory=utc_now)
    finished_at: datetime | None = None
    duration_ms: int = 0
    tool_calls: int = 0
    tool_failures: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0


class RunRecord(BaseModel):
    """Persisted record of a run, returned by the API and written to ``runs/``."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    status: RunStatus = RunStatus.QUEUED
    brief: ResearchBrief
    report: ResearchReport | None = None
    metrics: RunMetrics = Field(default_factory=RunMetrics)
    error: str | None = None
    guardrail_notes: list[str] = Field(default_factory=list)
    artifacts: dict[str, str] = Field(default_factory=dict)
