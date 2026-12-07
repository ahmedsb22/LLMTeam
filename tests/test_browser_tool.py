"""Browser tool tests.

These run without a browser: plan validation is pure, and the "not installed" path must fail
with an actionable message rather than an exception.
"""

from __future__ import annotations

import pytest

from llmteam.tools import browser as browser_tools


def test_empty_plan_is_rejected() -> None:
    result = browser_tools.run_automation_plan([])
    assert not result.ok
    assert "empty" in (result.error or "")


def test_unknown_action_is_rejected() -> None:
    result = browser_tools.run_automation_plan([{"action": "teleport", "url": "https://example.org"}])
    assert not result.ok
    assert "unsupported action" in (result.error or "")


def test_goto_requires_url() -> None:
    result = browser_tools.run_automation_plan([{"action": "goto"}])
    assert not result.ok
    assert "missing url" in (result.error or "")


def test_click_requires_selector() -> None:
    result = browser_tools.run_automation_plan([{"action": "click"}])
    assert not result.ok
    assert "missing selector" in (result.error or "")


def test_plan_size_is_capped() -> None:
    steps = [{"action": "wait", "seconds": 0}] * (browser_tools.MAX_STEPS + 1)
    result = browser_tools.run_automation_plan(steps)
    assert not result.ok
    assert "exceeds" in (result.error or "")


@pytest.mark.skipif(browser_tools.browser_available(), reason="Playwright is installed")
def test_missing_playwright_is_reported_cleanly() -> None:
    assert browser_tools.browser_available() is False
    result = browser_tools.browse_page("https://example.org")
    assert not result.ok
    assert "Playwright" in (result.error or "")


def test_iter_plans_filters_invalid_steps() -> None:
    steps = [{"action": "goto", "url": "https://example.org"}, {"action": "nope"}]
    assert len(list(browser_tools.iter_plans(steps))) == 1
