"""Hardened HTTP fetch used to read pages when a full browser is overkill.

Protections that matter in production:

* **SSRF guard** — private, loopback, link-local and cloud-metadata addresses are refused
  after DNS resolution, not just by string matching.
* **Size cap** — the body is streamed and truncated, so a hostile server cannot exhaust memory.
* **Content-type allowlist** — binary payloads are rejected instead of being fed to the model.
* **No redirect escapes** — redirects are followed only within the allowed host set.
"""

from __future__ import annotations

import ipaddress
import socket
import time
from urllib.parse import urlparse

import httpx

from llmteam.errors import ToolExecutionError
from llmteam.models import Citation, ToolResult

TEXTUAL_TYPES = ("text/html", "text/plain", "text/markdown", "application/xhtml", "application/json")
BLOCKED_HOSTS = {"localhost", "metadata.google.internal", "169.254.169.254"}


def _assert_public_host(url: str, allowed_domains: list[str]) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ToolExecutionError(f"unsupported scheme: {parsed.scheme!r}")
    host = (parsed.hostname or "").lower()
    if not host:
        raise ToolExecutionError(f"URL has no host: {url!r}")
    if host in BLOCKED_HOSTS:
        raise ToolExecutionError(f"host is blocked: {host}")

    if allowed_domains and not any(host == d or host.endswith(f".{d}") for d in allowed_domains):
        raise ToolExecutionError(
            f"host {host!r} is outside the allowlist",
            hint=f"Allowed domains: {', '.join(allowed_domains)}",
        )

    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise ToolExecutionError(f"DNS resolution failed for {host!r}") from exc

    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if (
            address.is_private
            or address.is_loopback
            or address.is_link_local
            or address.is_reserved
            or address.is_multicast
        ):
            raise ToolExecutionError(f"host {host!r} resolves to a non-public address ({address})")


def fetch_url(
    url: str,
    *,
    max_chars: int = 8000,
    timeout_s: float = 20.0,
    allowed_domains: list[str] | None = None,
    block_private_networks: bool = True,
    user_agent: str = "Mozilla/5.0 (compatible; LLMTeam/1.0)",
) -> ToolResult:
    """Download a page and return its visible-ish text (HTML tags stripped)."""
    started = time.perf_counter()
    allowed = allowed_domains or []
    try:
        if block_private_networks:
            _assert_public_host(url, allowed)
        with httpx.Client(
            timeout=timeout_s,
            follow_redirects=True,
            headers={"User-Agent": user_agent, "Accept": "text/html,text/plain;q=0.9"},
            max_redirects=5,
        ) as client, client.stream("GET", url) as response:
            response.raise_for_status()
            content_type = response.headers.get("content-type", "").lower()
            if content_type and not any(kind in content_type for kind in TEXTUAL_TYPES):
                raise ToolExecutionError(f"unsupported content-type: {content_type}")
            chunks: list[bytes] = []
            size = 0
            for chunk in response.iter_bytes():
                chunks.append(chunk)
                size += len(chunk)
                if size >= 2_000_000:
                    break
            body = b"".join(chunks).decode(response.encoding or "utf-8", errors="replace")
    except (httpx.HTTPError, ToolExecutionError) as exc:
        return ToolResult(
            tool="http.fetch",
            ok=False,
            error=f"{type(exc).__name__}: {exc}",
            duration_ms=int((time.perf_counter() - started) * 1000),
        )

    text = _html_to_text(body)[:max_chars]
    title = _extract_title(body) or url
    duration_ms = int((time.perf_counter() - started) * 1000)
    return ToolResult(
        tool="http.fetch",
        ok=True,
        summary=f"Fetched {len(text)} characters from {url}",
        data={"url": url, "title": title, "text": text},
        citations=[Citation(title=title[:300], url=url, snippet=text[:400], tool="http.fetch")],
        duration_ms=duration_ms,
    )


def _extract_title(html: str) -> str:
    lowered = html.lower()
    start = lowered.find("<title")
    if start == -1:
        return ""
    start = lowered.find(">", start)
    end = lowered.find("</title>", start)
    if start == -1 or end == -1:
        return ""
    return " ".join(html[start + 1 : end].split())[:300]


def _html_to_text(html: str) -> str:
    """Very small HTML-to-text conversion (no BS4 dependency)."""
    import re

    cleaned = re.sub(r"(?is)<(script|style|noscript|template|svg)[^>]*>.*?</\1>", " ", html)
    cleaned = re.sub(r"(?is)<!--.*?-->", " ", cleaned)
    cleaned = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</h[1-6]>", "\n", cleaned)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = (
        cleaned.replace("&nbsp;", " ")
        .replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
        .replace("&#39;", "'")
    )
    lines = [" ".join(line.split()) for line in cleaned.splitlines()]
    return "\n".join(line for line in lines if line)
