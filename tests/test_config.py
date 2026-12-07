"""Configuration tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from llmteam.config import Settings
from llmteam.errors import ConfigurationError


def test_paths_resolve_inside_base_dir(tmp_path: Path) -> None:
    settings = Settings(base_dir=tmp_path, llm_api_key="sk-test")
    assert settings.workspace == (tmp_path / "workspace").resolve()
    assert settings.runs == (tmp_path / "runs").resolve()
    assert settings.artifacts == (tmp_path / "artifacts").resolve()
    assert settings.knowledge == (tmp_path / "knowledge").resolve()


def test_ensure_directories_creates_everything(tmp_path: Path) -> None:
    settings = Settings(base_dir=tmp_path, llm_api_key="sk-test")
    settings.ensure_directories()
    for path in (settings.workspace, settings.runs, settings.artifacts, settings.knowledge):
        assert path.is_dir()


def test_env_prefix_and_csv_lists(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("LLMTEAM_API_KEYS", "alpha, beta ,gamma")
    monkeypatch.setenv("LLMTEAM_LOG_LEVEL", "debug")
    monkeypatch.setenv("LLMTEAM_BROWSER_ALLOWED_DOMAINS", "example.org,example.com")
    settings = Settings(base_dir=tmp_path, llm_api_key="sk-test")
    assert settings.api_keys == ["alpha", "beta", "gamma"]
    assert settings.log_level == "DEBUG"
    assert settings.browser_allowed_domains == ["example.org", "example.com"]


def test_invalid_log_level_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        Settings(base_dir=tmp_path, log_level="chatty")


def test_validate_for_run_requires_credentials(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    settings = Settings(base_dir=tmp_path, llm_api_key=None)
    assert settings.llm_api_key is None
    with pytest.raises(ConfigurationError):
        settings.validate_for_run()


def test_validate_for_run_rejects_keyless_search_provider(tmp_path: Path) -> None:
    settings = Settings(
        base_dir=tmp_path,
        llm_api_key="sk-test",
        search_provider="tavily",
        search_api_key=None,
    )
    with pytest.raises(ConfigurationError):
        settings.validate_for_run()


def test_redacted_hides_secrets(tmp_path: Path) -> None:
    settings = Settings(base_dir=tmp_path, llm_api_key="sk-super-secret", api_keys=["abc"])
    payload = settings.redacted()
    assert payload["llm_api_key"] == "***"
    assert "sk-super-secret" not in str(payload)
    assert payload["api_keys"] == "1 key(s)"
