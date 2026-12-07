"""Model provider wiring.

LLMTeam speaks to any provider that offers an OpenAI-compatible endpoint (OpenAI, Azure
OpenAI gateways, OpenRouter, Groq, Together, vLLM, Ollama, LM Studio) via CrewAI's ``LLM``
wrapper, which delegates to LiteLLM. Provider quirks stay here so agents stay declarative.
"""

from __future__ import annotations

from typing import Any

from llmteam.config import Settings
from llmteam.errors import ConfigurationError
from llmteam.logging import get_logger

log = get_logger(__name__)


def normalise_model_id(model: str) -> str:
    """Ensure LiteLLM receives a ``provider/model`` identifier."""
    if "/" in model:
        return model
    return f"openai/{model}"


def build_llm(settings: Settings, *, model: str | None = None) -> Any:
    """Create a CrewAI ``LLM`` instance from settings."""
    try:
        from crewai import LLM
    except ImportError as exc:  # pragma: no cover - crewai is a hard dependency
        raise ConfigurationError(
            "crewai is not installed", hint='Install the project with `uv sync` or `pip install -e ".[dev]"`.'
        ) from exc

    if not settings.llm_api_key:
        raise ConfigurationError(
            "No model credentials configured.",
            hint="Set LLMTEAM_LLM_API_KEY (or OPENAI_API_KEY) in .env.",
        )

    model_id = normalise_model_id(model or settings.llm_model)
    kwargs: dict[str, Any] = {
        "model": model_id,
        "temperature": settings.llm_temperature,
        "max_tokens": settings.llm_max_tokens,
        "api_key": settings.llm_api_key,
        "timeout": settings.llm_timeout_s,
        "max_retries": settings.llm_max_retries,
    }
    if settings.llm_base_url:
        kwargs["base_url"] = settings.llm_base_url

    log.debug("llm.configured", model=model_id, base_url=settings.llm_base_url or "provider-default")
    return LLM(**kwargs)


def build_fallback_llm(settings: Settings) -> Any | None:
    """Secondary model used by the writer when the primary provider degrades."""
    if not settings.fallback_model or not settings.llm_api_key:
        return None
    try:
        return build_llm(settings, model=settings.fallback_model)
    except ConfigurationError:
        return None
