"""Configuration for LLMTeam.

A single :class:`Settings` object is the source of truth for every subsystem. Values come
from environment variables (prefix ``LLMTEAM_``) or a local ``.env`` file, which makes the
same code runnable from a laptop, CI and a container without edits.

Every path defaults **inside the repository** so that runs, screenshots and memory never
leak into the rest of the machine.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from llmteam.errors import ConfigurationError

SearchProvider = Literal["duckduckgo", "tavily", "webz", "none"]


class Settings(BaseSettings):
    """Runtime configuration.

    Example:
        >>> settings = Settings(llm_api_key="sk-test")          # doctest: +SKIP
        >>> settings.workspace_dir.name                          # doctest: +SKIP
        'workspace'
    """

    model_config = SettingsConfigDict(
        env_prefix="LLMTEAM_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        # Lists are parsed by ``_split_csv`` below: both ``a,b`` and JSON arrays work.
        enable_decoding=False,
    )

    # ---- Project layout -------------------------------------------------
    base_dir: Path = Field(default_factory=Path.cwd, description="Repository root.")
    workspace_dir: Path | None = Field(default=None, description="Sandbox for file tools.")
    runs_dir: Path | None = Field(default=None, description="Persisted run records.")
    artifacts_dir: Path | None = Field(default=None, description="Screenshots, downloads, exports.")
    knowledge_dir: Path | None = Field(default=None, description="Local RAG corpus.")

    # ---- Model provider --------------------------------------------------
    llm_model: str = Field(default="openai/gpt-4o-mini", description="LiteLLM-style model id.")
    llm_api_key: str | None = Field(default=None, repr=False)
    llm_base_url: str | None = Field(default=None, description="OpenAI-compatible gateway URL.")
    llm_temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    llm_max_tokens: int = Field(default=2048, ge=128, le=32768)
    llm_timeout_s: float = Field(default=120.0, gt=0, le=600)
    llm_max_retries: int = Field(default=2, ge=0, le=10)
    fallback_model: str | None = Field(
        default=None, description="Model used when the primary provider fails."
    )

    # ---- Web search ------------------------------------------------------
    search_provider: SearchProvider = "duckduckgo"
    search_api_key: str | None = Field(default=None, repr=False)
    search_max_results: int = Field(default=8, ge=1, le=25)
    search_region: str = "wt-wt"
    search_timeout_s: float = Field(default=20.0, gt=0, le=120)

    # ---- Browser (Playwright) -------------------------------------------
    browser_enabled: bool = True
    browser_headless: bool = True
    browser_timeout_s: float = Field(default=30.0, gt=0, le=180)
    browser_max_chars: int = Field(default=12000, ge=500, le=200_000)
    browser_max_pages: int = Field(default=6, ge=1, le=50)
    browser_allowed_domains: list[str] = Field(
        default_factory=list,
        description="Empty means 'any public domain'. Entries are suffix matches.",
    )
    browser_block_private_networks: bool = True
    browser_user_agent: str = (
        "Mozilla/5.0 (compatible; LLMTeam/1.0; +https://github.com/ahmedsb22/LLMTeam)"
    )

    # ---- Orchestration ---------------------------------------------------
    max_rpm: int = Field(default=60, ge=1, le=1000)
    max_iterations: int = Field(default=12, ge=1, le=50)
    review_rounds: int = Field(default=1, ge=0, le=3)
    require_citations: bool = True
    min_citation_coverage: float = Field(default=0.6, ge=0.0, le=1.0)
    human_approval: bool = Field(
        default=False, description="Pause for an operator decision before publishing."
    )

    # ---- Guardrails ------------------------------------------------------
    max_input_chars: int = Field(default=8000, ge=100, le=100_000)
    redact_pii: bool = True
    block_prompt_injection: bool = True

    # ---- Code execution sandbox -----------------------------------------
    allow_code_execution: bool = False
    code_exec_timeout_s: float = Field(default=10.0, gt=0, le=120)
    code_exec_max_output_chars: int = Field(default=4000, ge=100, le=100_000)

    # ---- HTTP / API service ---------------------------------------------
    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8000, ge=1, le=65535)
    api_keys: list[str] = Field(default_factory=list, description="Accepted bearer tokens.")
    rate_limit_per_minute: int = Field(default=30, ge=0, le=10_000)
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    # ---- Observability ---------------------------------------------------
    log_level: str = "INFO"
    log_json: bool = True
    telemetry_enabled: bool = False
    otel_endpoint: str | None = None
    langfuse_public_key: str | None = Field(default=None, repr=False)
    langfuse_secret_key: str | None = Field(default=None, repr=False)

    # ---- Validators ------------------------------------------------------
    @field_validator("log_level")
    @classmethod
    def _upper_level(cls, value: str) -> str:
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        normalised = value.upper()
        if normalised not in allowed:
            raise ValueError(f"log_level must be one of {sorted(allowed)}")
        return normalised

    @field_validator("browser_allowed_domains", "api_keys", "cors_origins", mode="before")
    @classmethod
    def _split_csv(cls, value: object) -> object:
        """Accept both ``a,b,c`` and JSON arrays for list-typed env vars."""
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("["):
                import json

                try:
                    parsed = json.loads(stripped)
                except ValueError:
                    parsed = None
                if isinstance(parsed, list):
                    return [str(item).strip() for item in parsed if str(item).strip()]
            return [item.strip() for item in stripped.split(",") if item.strip()]
        return value

    @model_validator(mode="after")
    def _resolve_paths_and_provider(self) -> Settings:
        root = self.base_dir.expanduser().resolve()
        self.base_dir = root
        self.workspace_dir = (self.workspace_dir or root / "workspace").expanduser().resolve()
        self.runs_dir = (self.runs_dir or root / "runs").expanduser().resolve()
        self.artifacts_dir = (self.artifacts_dir or root / "artifacts").expanduser().resolve()
        self.knowledge_dir = (self.knowledge_dir or root / "knowledge").expanduser().resolve()

        if not self.llm_api_key:
            import os

            self.llm_api_key = os.getenv("OPENAI_API_KEY") or os.getenv("LLM_API_KEY")
        if not self.llm_base_url:
            import os

            self.llm_base_url = os.getenv("OPENAI_BASE_URL") or os.getenv("OPENAI_API_BASE")
        if not self.search_api_key:
            import os

            self.search_api_key = os.getenv("TAVILY_API_KEY") or os.getenv("WEBZ_API_TOKEN")
            if self.search_api_key and os.getenv("TAVILY_API_KEY"):
                self.search_provider = "tavily"
        return self

    # ---- Helpers ---------------------------------------------------------
    def ensure_directories(self) -> None:
        """Create the runtime directories (idempotent, safe to call often)."""
        for path in (self.workspace_dir, self.runs_dir, self.artifacts_dir, self.knowledge_dir):
            if path is not None:
                path.mkdir(parents=True, exist_ok=True)

    def validate_for_run(self) -> None:
        """Fail fast with an actionable message instead of a provider stack trace."""
        if not self.llm_api_key:
            raise ConfigurationError(
                "No model credentials configured.",
                hint=(
                    "Set LLMTEAM_LLM_API_KEY (or OPENAI_API_KEY) in .env. "
                    "Any OpenAI-compatible endpoint works via LLMTEAM_LLM_BASE_URL. "
                    "Run `llmteam doctor` to check your setup."
                ),
            )
        if self.search_provider in {"tavily", "webz"} and not self.search_api_key:
            raise ConfigurationError(
                f"search_provider={self.search_provider!r} requires an API key.",
                hint="Set LLMTEAM_SEARCH_API_KEY, or use search_provider=duckduckgo.",
            )

    @property
    def workspace(self) -> Path:
        """Non-optional accessor for the file-tool sandbox."""
        return self.workspace_dir or self.base_dir / "workspace"

    @property
    def runs(self) -> Path:
        return self.runs_dir or self.base_dir / "runs"

    @property
    def artifacts(self) -> Path:
        return self.artifacts_dir or self.base_dir / "artifacts"

    @property
    def knowledge(self) -> Path:
        return self.knowledge_dir or self.base_dir / "knowledge"

    @property
    def auth_enabled(self) -> bool:
        return bool(self.api_keys)

    def redacted(self) -> dict[str, object]:
        """A log-safe dump: secrets replaced by a boolean 'set' flag."""
        payload = self.model_dump(mode="json")
        for secret in (
            "llm_api_key",
            "search_api_key",
            "langfuse_secret_key",
            "langfuse_public_key",
        ):
            payload[secret] = "***" if payload.get(secret) else None
        payload["api_keys"] = f"{len(self.api_keys)} key(s)" if self.api_keys else None
        return payload


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings singleton (call ``get_settings.cache_clear()`` in tests)."""
    return Settings()
