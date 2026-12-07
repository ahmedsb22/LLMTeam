"""Web search with pluggable providers.

Default is DuckDuckGo: no account, no key, works out of the box. Tavily and Webz.io are
supported for teams that need SLAs, news filters or higher rate limits — switch with
``LLMTEAM_SEARCH_PROVIDER`` and ``LLMTEAM_SEARCH_API_KEY``.
"""

from __future__ import annotations

import time

import httpx

from llmteam.errors import ToolExecutionError, ToolNotAvailableError
from llmteam.models import Citation, ToolResult

TAVILY_ENDPOINT = "https://api.tavily.com/search"
WEBZ_ENDPOINT = "https://api.webz.io/search"


def search_web(
    query: str,
    *,
    provider: str = "duckduckgo",
    api_key: str | None = None,
    max_results: int = 8,
    region: str = "wt-wt",
    timeout_s: float = 20.0,
) -> ToolResult:
    """Run a web search and return ranked results with citations."""
    started = time.perf_counter()
    query = query.strip()
    if not query:
        return ToolResult(tool="search.web", ok=False, error="empty query")

    try:
        if provider == "duckduckgo":
            results = _duckduckgo(query, max_results=max_results, region=region, timeout_s=timeout_s)
        elif provider == "tavily":
            results = _tavily(query, api_key, max_results, timeout_s)
        elif provider == "webz":
            results = _webz(query, api_key, max_results, timeout_s)
        elif provider == "none":
            raise ToolExecutionError(
                "web search is disabled",
                hint="Set LLMTEAM_SEARCH_PROVIDER=duckduckgo to enable it.",
            )
        else:
            raise ToolExecutionError(f"unknown search provider: {provider!r}")
    except ToolExecutionError as exc:
        return ToolResult(
            tool="search.web",
            ok=False,
            error=str(exc),
            duration_ms=int((time.perf_counter() - started) * 1000),
        )
    except Exception as exc:
        return ToolResult(
            tool="search.web",
            ok=False,
            error=f"{type(exc).__name__}: {exc}",
            duration_ms=int((time.perf_counter() - started) * 1000),
        )

    citations = [
        Citation(
            title=(item.get("title") or item.get("url") or "untitled")[:300],
            url=item.get("url", ""),
            snippet=(item.get("snippet") or "")[:1000],
            tool=f"search.{provider}",
        )
        for item in results
        if item.get("url")
    ]
    rendered = "\n".join(
        f"{index}. {c.title} — {c.url}\n   {c.snippet[:300]}"
        for index, c in enumerate(citations, start=1)
    )
    return ToolResult(
        tool="search.web",
        ok=True,
        summary=f"{len(citations)} result(s) for {query!r} via {provider}",
        data={"query": query, "provider": provider, "results": results, "rendered": rendered},
        citations=citations,
        duration_ms=int((time.perf_counter() - started) * 1000),
    )


def _duckduckgo(query: str, *, max_results: int, region: str, timeout_s: float) -> list[dict[str, str]]:
    try:
        from ddgs import DDGS
    except ImportError as exc:  # pragma: no cover - dependency is declared
        raise ToolNotAvailableError(
            "the 'ddgs' package is required for DuckDuckGo search",
            hint="pip install ddgs",
        ) from exc

    with DDGS(timeout=int(timeout_s)) as ddgs:
        raw = ddgs.text(query, region=region, max_results=max_results)
    return [
        {
            "title": item.get("title", ""),
            "url": item.get("href") or item.get("url") or "",
            "snippet": item.get("body") or item.get("snippet") or "",
        }
        for item in (raw or [])
    ]


def _tavily(query: str, api_key: str | None, max_results: int, timeout_s: float) -> list[dict[str, str]]:
    if not api_key:
        raise ToolExecutionError("Tavily requires LLMTEAM_SEARCH_API_KEY")
    response = httpx.post(
        TAVILY_ENDPOINT,
        json={
            "api_key": api_key,
            "query": query,
            "max_results": max_results,
            "include_answer": False,
        },
        timeout=timeout_s,
    )
    response.raise_for_status()
    payload = response.json()
    return [
        {"title": item.get("title", ""), "url": item.get("url", ""), "snippet": item.get("content", "")}
        for item in payload.get("results", [])
    ]


def _webz(query: str, api_key: str | None, max_results: int, timeout_s: float) -> list[dict[str, str]]:
    if not api_key:
        raise ToolExecutionError("Webz.io requires LLMTEAM_SEARCH_API_KEY")
    response = httpx.get(
        WEBZ_ENDPOINT,
        params={"q": query, "size": max_results, "format": "json"},
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=timeout_s,
    )
    response.raise_for_status()
    payload = response.json()
    return [
        {
            "title": item.get("title", ""),
            "url": item.get("url", ""),
            "snippet": (item.get("text") or "")[:1000],
        }
        for item in payload.get("posts", [])
    ]
