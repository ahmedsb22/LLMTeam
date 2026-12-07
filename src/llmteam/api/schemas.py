"""HTTP contracts.

Kept separate from the domain models so the public API can evolve without breaking the crews.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from llmteam.models import Depth, ResearchReport, RunStatus


class RunRequest(BaseModel):
    """Body of ``POST /v1/runs``."""

    model_config = ConfigDict(extra="forbid", json_schema_extra={
        "examples": [
            {
                "topic": "EU AI Act obligations for LLM vendors",
                "audience": "compliance leads",
                "language": "en",
                "depth": "standard",
                "max_sources": 6,
            }
        ]
    })

    topic: str = Field(..., min_length=3, max_length=500)
    audience: str = Field(default="technical decision makers", max_length=200)
    language: str = Field(default="en", max_length=12)
    depth: Depth = Depth.STANDARD
    max_sources: int = Field(default=6, ge=1, le=20)
    must_include: list[str] = Field(default_factory=list, max_length=10)
    urls: list[str] = Field(default_factory=list, max_length=10)
    wait: bool = Field(
        default=False,
        description="Block until the run completes (demo/testing). Default queues it.",
    )
    dry_run: bool = Field(default=False, description="Validate the crew without calling the model.")


class RunSummary(BaseModel):
    """Compact representation for listings."""

    run_id: str
    status: RunStatus
    topic: str
    started_at: str
    duration_ms: int


class RunResponse(BaseModel):
    """Full run payload."""

    run_id: str
    status: RunStatus
    report: ResearchReport | None = None
    error: str | None = None
    guardrail_notes: list[str] = Field(default_factory=list)
    metrics: dict[str, object] = Field(default_factory=dict)
    artifacts: dict[str, str] = Field(default_factory=dict)


class ToolInfo(BaseModel):
    name: str
    description: str
    args: list[str]


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    checks: dict[str, bool] = Field(default_factory=dict)
