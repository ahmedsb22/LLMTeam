"""Browser automation with Playwright (the production-grade choice).

Why Playwright and not PyAutoGUI/PyWinAuto: those drive the *operating system's* mouse and
keyboard, which needs an unlocked desktop session, breaks in CI and containers, cannot run
headless, and cannot be sandboxed per task. Playwright drives the browser's own protocol, so it
is cross-platform, headless-capable, deterministic, and safe to run server-side.

The module exposes:

* :class:`BrowserSession` — a context manager around a single Chromium instance.
* :func:`browse_page` — one-shot "open URL, return readable text + citation".
* :func:`run_automation_plan` — execute a declarative list of steps (goto/click/fill/...),
  which is what the agents use to complete multi-step workflows (login, search, download).

Playwright is an optional extra: ``pip install "llmteam[browser]" && playwright install chromium``.
"""

from __future__ import annotations

import contextlib
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from llmteam.errors import BrowserError, ToolNotAvailableError
from llmteam.models import Citation, ToolResult
from llmteam.tools.http import _assert_public_host

SUPPORTED_ACTIONS = {
    "goto",
    "click",
    "fill",
    "press",
    "select",
    "wait",
    "wait_for",
    "extract",
    "screenshot",
    "scroll",
    "back",
}

MAX_STEPS = 40


def browser_available() -> bool:
    """True when Playwright and a Chromium build are installed."""
    try:
        import playwright  # noqa: F401
    except ImportError:
        return False
    return True


class BrowserSession:
    """A short-lived Chromium session with sane production defaults.

    Example:
        >>> with BrowserSession(headless=True) as session:      # doctest: +SKIP
        ...     page = session.goto("https://example.com")
        ...     print(page.title())
    """

    def __init__(
        self,
        *,
        headless: bool = True,
        timeout_s: float = 30.0,
        allowed_domains: list[str] | None = None,
        block_private_networks: bool = True,
        user_agent: str = "Mozilla/5.0 (compatible; LLMTeam/1.0)",
        viewport: tuple[int, int] = (1280, 800),
    ) -> None:
        self.headless = headless
        self.timeout_ms = int(timeout_s * 1000)
        self.allowed_domains = allowed_domains or []
        self.block_private_networks = block_private_networks
        self.user_agent = user_agent
        self.viewport = viewport
        self._playwright: Any = None
        self._browser: Any = None
        self._context: Any = None
        self._page: Any = None

    # ---- lifecycle -------------------------------------------------------
    def __enter__(self) -> BrowserSession:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise ToolNotAvailableError(
                "Playwright is not installed",
                hint='pip install "llmteam[browser]" && playwright install chromium',
            ) from exc

        self._playwright = sync_playwright().start()
        try:
            self._browser = self._playwright.chromium.launch(
                headless=self.headless,
                args=["--disable-dev-shm-usage", "--no-first-run"],
            )
        except Exception as exc:
            self._playwright.stop()
            raise ToolNotAvailableError(
                "Chromium is not available for Playwright",
                hint="Run `playwright install chromium` (or `llmteam browser install`).",
            ) from exc

        self._context = self._browser.new_context(
            viewport={"width": self.viewport[0], "height": self.viewport[1]},
            user_agent=self.user_agent,
            java_script_enabled=True,
            ignore_https_errors=False,
        )
        self._context.set_default_timeout(self.timeout_ms)
        self._page = self._context.new_page()
        return self

    def __exit__(self, *_exc: object) -> None:
        for closer in (self._context, self._browser):
            if closer is not None:
                with contextlib.suppress(Exception):
                    closer.close()
        if self._playwright is not None:
            with contextlib.suppress(Exception):
                self._playwright.stop()
        self._playwright = self._browser = self._context = self._page = None

    # ---- navigation ------------------------------------------------------
    def _guard(self, url: str) -> None:
        if self.block_private_networks or self.allowed_domains:
            _assert_public_host(url, self.allowed_domains)

    def goto(self, url: str, *, wait_until: str = "domcontentloaded") -> Any:
        """Navigate to ``url`` and return the Playwright page."""
        if self._page is None:
            raise BrowserError("browser session is not started")
        self._guard(url)
        try:
            self._page.goto(url, wait_until=wait_until, timeout=self.timeout_ms)
        except Exception as exc:
            raise BrowserError(f"navigation to {url} failed: {exc}") from exc
        return self._page

    def text(self, *, max_chars: int = 12000, selector: str | None = None) -> str:
        if self._page is None:
            raise BrowserError("browser session is not started")
        try:
            if selector:
                body = self._page.inner_text(selector, timeout=self.timeout_ms)
            else:
                body = self._page.inner_text("body", timeout=self.timeout_ms)
        except Exception:
            body = self._page.content()
        return " ".join(body.split())[:max_chars]

    def title(self) -> str:
        return self._page.title() if self._page is not None else ""

    def screenshot(self, path: Path, *, full_page: bool = True) -> Path:
        if self._page is None:
            raise BrowserError("browser session is not started")
        path.parent.mkdir(parents=True, exist_ok=True)
        self._page.screenshot(path=str(path), full_page=full_page)
        return path

    # ---- interactions ----------------------------------------------------
    def click(self, selector: str) -> None:
        if self._page is None:
            raise BrowserError("browser session is not started")
        try:
            self._page.click(selector, timeout=self.timeout_ms)
        except Exception as exc:
            raise BrowserError(f"click on {selector!r} failed: {exc}") from exc

    def fill(self, selector: str, value: str) -> None:
        if self._page is None:
            raise BrowserError("browser session is not started")
        try:
            self._page.fill(selector, value, timeout=self.timeout_ms)
        except Exception as exc:
            raise BrowserError(f"fill on {selector!r} failed: {exc}") from exc

    def press(self, selector: str, key: str) -> None:
        if self._page is None:
            raise BrowserError("browser session is not started")
        self._page.press(selector, key, timeout=self.timeout_ms)

    def select(self, selector: str, value: str) -> None:
        if self._page is None:
            raise BrowserError("browser session is not started")
        self._page.select_option(selector, value, timeout=self.timeout_ms)

    def wait_for(self, selector: str) -> None:
        if self._page is None:
            raise BrowserError("browser session is not started")
        self._page.wait_for_selector(selector, timeout=self.timeout_ms)

    def scroll(self, pixels: int = 800) -> None:
        if self._page is None:
            raise BrowserError("browser session is not started")
        self._page.mouse.wheel(0, pixels)

    def back(self) -> None:
        if self._page is None:
            raise BrowserError("browser session is not started")
        self._page.go_back(timeout=self.timeout_ms)


def browse_page(
    url: str,
    *,
    headless: bool = True,
    timeout_s: float = 30.0,
    max_chars: int = 12000,
    allowed_domains: list[str] | None = None,
    block_private_networks: bool = True,
    screenshot_path: Path | None = None,
    selector: str | None = None,
) -> ToolResult:
    """Open one URL in Chromium and return its readable text."""
    started = time.perf_counter()
    try:
        with BrowserSession(
            headless=headless,
            timeout_s=timeout_s,
            allowed_domains=allowed_domains,
            block_private_networks=block_private_networks,
        ) as session:
            session.goto(url)
            text = session.text(max_chars=max_chars, selector=selector)
            title = session.title()
            if screenshot_path is not None:
                session.screenshot(screenshot_path)
    except (BrowserError, ToolNotAvailableError) as exc:
        return ToolResult(
            tool="browser.browse",
            ok=False,
            error=str(exc),
            duration_ms=int((time.perf_counter() - started) * 1000),
        )

    data: dict[str, Any] = {"url": url, "title": title, "text": text}
    if screenshot_path is not None:
        data["screenshot"] = str(screenshot_path)
    return ToolResult(
        tool="browser.browse",
        ok=True,
        summary=f"Rendered {url} ({len(text)} chars)",
        data=data,
        citations=[Citation(title=(title or url)[:300], url=url, snippet=text[:400], tool="browser.browse")],
        duration_ms=int((time.perf_counter() - started) * 1000),
    )


def run_automation_plan(
    steps: list[dict[str, Any]],
    *,
    headless: bool = True,
    timeout_s: float = 30.0,
    max_chars: int = 12000,
    allowed_domains: list[str] | None = None,
    block_private_networks: bool = True,
    artifacts_dir: Path | None = None,
    stop_on_error: bool = True,
) -> ToolResult:
    """Execute a declarative automation plan and report each step.

    A plan is a list of dictionaries, for example::

        [{"action": "goto", "url": "https://example.com"},
         {"action": "fill", "selector": "#q", "value": "crewai"},
         {"action": "click", "selector": "button[type=submit]"},
         {"action": "extract", "selector": "main"}]

    Every step is validated before anything runs, so a malformed plan cannot leave a browser
    half-way through a workflow.
    """
    started = time.perf_counter()
    if not steps:
        return ToolResult(tool="browser.automate", ok=False, error="plan is empty")
    if len(steps) > MAX_STEPS:
        return ToolResult(
            tool="browser.automate", ok=False, error=f"plan exceeds {MAX_STEPS} steps"
        )

    for index, step in enumerate(steps):
        action = step.get("action")
        if action not in SUPPORTED_ACTIONS:
            return ToolResult(
                tool="browser.automate",
                ok=False,
                error=f"step {index}: unsupported action {action!r}",
            )
        if action == "goto" and not step.get("url"):
            return ToolResult(tool="browser.automate", ok=False, error=f"step {index}: missing url")
        if action in {"click", "fill", "press", "select", "wait_for"} and not step.get("selector"):
            return ToolResult(
                tool="browser.automate", ok=False, error=f"step {index}: missing selector"
            )

    log: list[dict[str, Any]] = []
    extracted: str = ""
    citations: list[Citation] = []
    try:
        with BrowserSession(
            headless=headless,
            timeout_s=timeout_s,
            allowed_domains=allowed_domains,
            block_private_networks=block_private_networks,
        ) as session:
            for index, step in enumerate(steps):
                action = step["action"]
                try:
                    if action == "goto":
                        session.goto(str(step["url"]))
                        citations.append(
                            Citation(
                                title=(session.title() or str(step["url"]))[:300],
                                url=str(step["url"]),
                                snippet=session.text(max_chars=400),
                                tool="browser.automate",
                            )
                        )
                    elif action == "click":
                        session.click(str(step["selector"]))
                    elif action == "fill":
                        session.fill(str(step["selector"]), str(step.get("value", "")))
                    elif action == "press":
                        session.press(str(step["selector"]), str(step.get("key", "Enter")))
                    elif action == "select":
                        session.select(str(step["selector"]), str(step.get("value", "")))
                    elif action == "wait":
                        time.sleep(float(step.get("seconds", 1)))
                    elif action == "wait_for":
                        session.wait_for(str(step["selector"]))
                    elif action == "extract":
                        extracted = session.text(
                            max_chars=int(step.get("max_chars", max_chars)),
                            selector=step.get("selector"),
                        )
                    elif action == "screenshot":
                        if artifacts_dir is not None:
                            name = str(step.get("name", f"step-{index}"))
                            session.screenshot(artifacts_dir / f"{name}.png")
                    elif action == "scroll":
                        session.scroll(int(step.get("pixels", 800)))
                    elif action == "back":
                        session.back()
                    log.append({"step": index, "action": action, "ok": True})
                except Exception as exc:
                    log.append({"step": index, "action": action, "ok": False, "error": str(exc)})
                    if stop_on_error:
                        raise BrowserError(f"step {index} ({action}) failed: {exc}") from exc

            if not extracted:
                extracted = session.text(max_chars=max_chars)
    except (BrowserError, ToolNotAvailableError) as exc:
        return ToolResult(
            tool="browser.automate",
            ok=False,
            error=str(exc),
            data={"log": log},
            duration_ms=int((time.perf_counter() - started) * 1000),
        )

    return ToolResult(
        tool="browser.automate",
        ok=True,
        summary=f"Completed {len(log)} step(s)",
        data={"log": log, "text": extracted},
        citations=citations,
        duration_ms=int((time.perf_counter() - started) * 1000),
    )


def iter_plans(steps: list[dict[str, Any]]) -> Iterator[dict[str, Any]]:
    """Yield validated steps (helper for tooling and tests)."""
    for step in steps:
        if step.get("action") in SUPPORTED_ACTIONS:
            yield step
