"""HTTP fetch tests: SSRF protection and HTML extraction."""

from __future__ import annotations

import pytest

from llmteam.errors import ToolExecutionError
from llmteam.tools.http import _assert_public_host, _extract_title, _html_to_text, fetch_url


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost/admin",
        "http://127.0.0.1:8000/",
        "http://169.254.169.254/latest/meta-data/",
        "file:///etc/passwd",
    ],
)
def test_blocked_targets(url: str) -> None:
    with pytest.raises(ToolExecutionError):
        _assert_public_host(url, [])


def test_allowlist_rejects_other_domains() -> None:
    with pytest.raises(ToolExecutionError):
        _assert_public_host("https://evil.example.com/x", ["example.org"])


def test_fetch_of_blocked_host_returns_error_result() -> None:
    result = fetch_url("http://localhost:8080/", block_private_networks=True)
    assert not result.ok
    assert result.error


def test_html_to_text_strips_markup_and_scripts() -> None:
    html = "<html><head><title>T</title><script>bad()</script></head><body><h1>Hello</h1><p>World</p></body></html>"
    text = _html_to_text(html)
    assert "Hello" in text
    assert "World" in text
    assert "bad()" not in text
    assert "<h1>" not in text


def test_extract_title() -> None:
    assert _extract_title("<html><head><title>My Page</title></head></html>") == "My Page"
    assert _extract_title("<html></html>") == ""


def test_html_entities_are_decoded() -> None:
    assert "&" in _html_to_text("<p>Tom &amp; Jerry</p>")
