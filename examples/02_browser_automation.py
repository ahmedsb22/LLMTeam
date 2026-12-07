"""Browser automation: one page, then a multi-step workflow.

    pip install "llmteam[browser]"
    llmteam browser install
    python examples/02_browser_automation.py

Why Playwright: it drives the browser's own protocol, so it runs headless on Linux, Windows and
macOS, inside containers and CI. PyAutoGUI/PyWinAuto move the *operating system* cursor and need an
unlocked desktop session — unusable server-side.
"""

from __future__ import annotations

from llmteam.config import get_settings
from llmteam.tools.browser import browse_page, run_automation_plan


def single_page() -> None:
    """Render a page and print its readable text."""
    settings = get_settings()
    result = browse_page(
        "https://example.com",
        headless=settings.browser_headless,
        timeout_s=settings.browser_timeout_s,
        screenshot_path=settings.artifacts / "example.png",
    )
    if not result.ok:
        print(f"browse failed: {result.error}")
        return
    print(result.data["title"])
    print(result.data["text"][:600])
    print(f"screenshot: {result.data.get('screenshot')}")


def multi_step() -> None:
    """Fill a search box, submit it, and extract the results region."""
    settings = get_settings()
    plan = [
        {"action": "goto", "url": "https://duckduckgo.com/?q=crewai+multi-agent"},
        {"action": "wait_for", "selector": "body"},
        {"action": "extract", "max_chars": 3000},
        {"action": "screenshot", "name": "search-results"},
    ]
    result = run_automation_plan(
        plan,
        headless=settings.browser_headless,
        artifacts_dir=settings.artifacts,
        allowed_domains=settings.browser_allowed_domains,
    )
    if not result.ok:
        print(f"plan failed: {result.error}")
        for step in result.data.get("log", []):
            print(step)
        return
    print(result.summary)
    print(result.data["text"][:800])


if __name__ == "__main__":
    single_page()
    print("-" * 60)
    multi_step()
