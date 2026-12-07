"""Exception hierarchy for LLMTeam.

All errors raised deliberately by the package derive from :class:`LLMTeamError` so that
callers (CLI, API, tests) can distinguish expected operational failures from bugs.
"""

from __future__ import annotations


class LLMTeamError(Exception):
    """Base class for every error raised by LLMTeam."""

    exit_code: int = 1

    def __init__(self, message: str, *, hint: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint

    def __str__(self) -> str:  # pragma: no cover - trivial formatting
        return f"{self.message} (hint: {self.hint})" if self.hint else self.message


class ConfigurationError(LLMTeamError):
    """Raised when configuration is missing or inconsistent."""

    exit_code = 2


class GuardrailViolation(LLMTeamError):
    """Raised when an input or output trips a safety guardrail."""

    exit_code = 3


class ToolExecutionError(LLMTeamError):
    """Raised when a tool cannot complete its work."""

    exit_code = 4


class ToolNotAvailableError(ToolExecutionError):
    """Raised when a tool's optional runtime dependency is not installed."""

    exit_code = 5


class BrowserError(ToolExecutionError):
    """Raised for Playwright / browser automation failures."""


class SandboxViolation(ToolExecutionError):
    """Raised when a path or command escapes the configured sandbox."""


class ProviderError(LLMTeamError):
    """Raised when the model provider fails or returns an unusable response."""

    exit_code = 6


class RunNotFoundError(LLMTeamError):
    """Raised when a run identifier is unknown."""

    exit_code = 7
