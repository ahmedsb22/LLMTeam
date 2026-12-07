"""LLMTeam — a production-grade multi-agent research and automation platform built on CrewAI.

The public surface is intentionally small: import :func:`llmteam.run_research` for the
synchronous entry point, or use :mod:`llmteam.cli` / :mod:`llmteam.api.app` for the
operational interfaces.
"""

from __future__ import annotations

from llmteam.config import Settings, get_settings
from llmteam.models import (
    Citation,
    Finding,
    ResearchBrief,
    ResearchReport,
    RunStatus,
    ToolResult,
)

__version__ = "1.0.0"

__all__ = [
    "Citation",
    "Finding",
    "ResearchBrief",
    "ResearchReport",
    "RunStatus",
    "Settings",
    "ToolResult",
    "__version__",
    "get_settings",
]
