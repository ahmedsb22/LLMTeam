"""CrewAI tool adapters.

The plain functions in :mod:`llmteam.tools` are wrapped here as CrewAI ``BaseTool`` subclasses
with typed argument schemas. Every tool returns a JSON string so the model receives a stable,
machine-readable payload instead of an unlabelled blob.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

from crewai.tools import BaseTool
from pydantic import BaseModel, ConfigDict, Field

from llmteam.config import Settings
from llmteam.logging import get_logger
from llmteam.memory import Store
from llmteam.models import ToolResult
from llmteam.observability import METRICS
from llmteam.retrieval import KnowledgeIndex
from llmteam.tools import browser as browser_tools
from llmteam.tools import files as file_tools
from llmteam.tools.http import fetch_url
from llmteam.tools.python_exec import run_python
from llmteam.tools.search import search_web

log = get_logger(__name__)


def _dump(result: ToolResult) -> str:
    METRICS.incr("llmteam_tool_calls_total", tool=result.tool, ok=str(result.ok))
    if not result.ok:
        METRICS.incr("llmteam_tool_failures_total", tool=result.tool)
    return result.model_dump_json(exclude={"citations": {"__all__": {"retrieved_at"}}})


class _RuntimeTool(BaseModel):
    """Mixin carrying the per-process runtime (settings, store, index) without serialising it."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    settings: Any = Field(default=None, exclude=True, repr=False)
    store: Any = Field(default=None, exclude=True, repr=False)
    index: Any = Field(default=None, exclude=True, repr=False)

    def _settings(self) -> Settings:
        if self.settings is None:  # pragma: no cover - always injected by the factory
            from llmteam.config import get_settings

            return get_settings()
        return cast(Settings, self.settings)


class WebSearchInput(BaseModel):
    query: str = Field(..., description="Search query, natural language or keywords.")
    max_results: int = Field(default=6, ge=1, le=15, description="How many results to return.")


class WebSearchTool(_RuntimeTool, BaseTool):
    """Search the public web and return ranked results with URLs and snippets."""

    name: str = "web_search"
    description: str = (
        "Search the public web. Use it first for any factual question. "
        "Returns a numbered list of titles, URLs and snippets."
    )
    args_schema: type[BaseModel] = WebSearchInput

    def _run(self, query: str, max_results: int = 6) -> str:
        s = self._settings()
        result = search_web(
            query,
            provider=s.search_provider,
            api_key=s.search_api_key,
            max_results=min(max_results, s.search_max_results),
            region=s.search_region,
            timeout_s=s.search_timeout_s,
        )
        return _dump(result)


class BrowseInput(BaseModel):
    url: str = Field(..., description="Absolute http(s) URL to open in Chromium.")
    selector: str | None = Field(default=None, description="Optional CSS selector to extract.")
    screenshot: bool = Field(default=False, description="Save a PNG screenshot to artifacts/.")


class BrowserTool(_RuntimeTool, BaseTool):
    """Render a JavaScript-heavy page in headless Chromium and extract its text."""

    name: str = "browse_page"
    description: str = (
        "Open a URL in a real headless Chromium browser (Playwright) and return the visible text. "
        "Use it when search snippets are insufficient or the page needs JavaScript."
    )
    args_schema: type[BaseModel] = BrowseInput

    def _run(self, url: str, selector: str | None = None, screenshot: bool = False) -> str:
        s = self._settings()
        if not s.browser_enabled:
            return _dump(
                ToolResult(tool="browser.browse", ok=False, error="browser automation is disabled")
            )
        shot: Path | None = None
        if screenshot:
            shot = s.artifacts_dir / f"{abs(hash(url)) % 10**8}-screenshot.png"  # type: ignore[operator]
        result = browser_tools.browse_page(
            url,
            headless=s.browser_headless,
            timeout_s=s.browser_timeout_s,
            max_chars=s.browser_max_chars,
            allowed_domains=s.browser_allowed_domains,
            block_private_networks=s.browser_block_private_networks,
            screenshot_path=shot,
            selector=selector,
        )
        return _dump(result)


class BrowserPlanInput(BaseModel):
    steps: list[dict[str, Any]] = Field(
        ...,
        description=(
            "Ordered steps. Supported actions: goto{url}, click{selector}, fill{selector,value}, "
            "press{selector,key}, select{selector,value}, wait{seconds}, wait_for{selector}, "
            "extract{selector?,max_chars?}, screenshot{name}, scroll{pixels}, back."
        ),
    )


class BrowserPlanTool(_RuntimeTool, BaseTool):
    """Run a multi-step browser workflow (login, search, paginate, extract)."""

    name: str = "run_browser_plan"
    description: str = (
        "Execute a sequence of browser actions in one session — for multi-step workflows such as "
        "filling a search form, clicking through results and extracting a table."
    )
    args_schema: type[BaseModel] = BrowserPlanInput

    def _run(self, steps: list[dict[str, Any]]) -> str:
        s = self._settings()
        if not s.browser_enabled:
            return _dump(
                ToolResult(tool="browser.automate", ok=False, error="browser automation is disabled")
            )
        result = browser_tools.run_automation_plan(
            steps,
            headless=s.browser_headless,
            timeout_s=s.browser_timeout_s,
            max_chars=s.browser_max_chars,
            allowed_domains=s.browser_allowed_domains,
            block_private_networks=s.browser_block_private_networks,
            artifacts_dir=s.artifacts_dir,
        )
        return _dump(result)


class FetchInput(BaseModel):
    url: str = Field(..., description="Absolute http(s) URL to fetch.")


class HttpFetchTool(_RuntimeTool, BaseTool):
    """Fast static fetch (no JavaScript) for articles, docs and JSON endpoints."""

    name: str = "fetch_page"
    description: str = (
        "Fetch a page over plain HTTP and return its text. Much faster than a browser: "
        "prefer it for static articles, documentation and JSON APIs."
    )
    args_schema: type[BaseModel] = FetchInput

    def _run(self, url: str) -> str:
        s = self._settings()
        result = fetch_url(
            url,
            max_chars=s.browser_max_chars,
            timeout_s=s.search_timeout_s,
            allowed_domains=s.browser_allowed_domains,
            block_private_networks=s.browser_block_private_networks,
            user_agent=s.browser_user_agent,
        )
        return _dump(result)


class KnowledgeInput(BaseModel):
    query: str = Field(..., description="What to look for in the internal corpus.")
    top_k: int = Field(default=4, ge=1, le=10)


class KnowledgeTool(_RuntimeTool, BaseTool):
    """Retrieve passages from the local ``knowledge/`` corpus (BM25 RAG)."""

    name: str = "search_knowledge"
    description: str = (
        "Search the internal knowledge base (files in knowledge/) with BM25. Use it for "
        "house style, product facts and policies that are not on the public web."
    )
    args_schema: type[BaseModel] = KnowledgeInput

    def _run(self, query: str, top_k: int = 4) -> str:
        index = cast(KnowledgeIndex | None, self.index)
        if index is None or len(index) == 0:
            return _dump(
                ToolResult(
                    tool="knowledge.search",
                    ok=False,
                    error="knowledge base is empty",
                    data={"hint": "Add .md files to the knowledge/ folder."},
                )
            )
        hits = index.search(query, top_k=top_k)
        payload = [
            {"source": hit.chunk.source, "score": round(hit.score, 3), "text": hit.chunk.text[:1200]}
            for hit in hits
        ]
        return _dump(
            ToolResult(
                tool="knowledge.search",
                ok=True,
                summary=f"{len(payload)} passage(s) for {query!r}",
                data={"query": query, "passages": payload},
            )
        )


class ReadFileInput(BaseModel):
    path: str = Field(..., description="Path relative to the workspace, e.g. 'notes/brief.md'.")


class ReadFileTool(_RuntimeTool, BaseTool):
    """Read a text file from the sandboxed workspace."""

    name: str = "read_file"
    description: str = "Read a UTF-8 text file from the workspace. Paths are relative to workspace/."
    args_schema: type[BaseModel] = ReadFileInput

    def _run(self, path: str) -> str:
        s = self._settings()
        assert s.workspace_dir is not None
        return _dump(file_tools.read_workspace_file(s.workspace_dir, path))


class WriteFileInput(BaseModel):
    path: str = Field(..., description="Path relative to the workspace, e.g. 'reports/draft.md'.")
    content: str = Field(..., description="Full UTF-8 text content to write.")


class WriteFileTool(_RuntimeTool, BaseTool):
    """Write a text file inside the sandboxed workspace."""

    name: str = "write_file"
    description: str = (
        "Write a Markdown/text file into the workspace (sandboxed, text extensions only). "
        "Use it to save drafts and intermediate artefacts."
    )
    args_schema: type[BaseModel] = WriteFileInput

    def _run(self, path: str, content: str) -> str:
        s = self._settings()
        assert s.workspace_dir is not None
        return _dump(file_tools.write_workspace_file(s.workspace_dir, path, content))


class PythonInput(BaseModel):
    code: str = Field(..., description="Self-contained Python 3 script, stdout is captured.")


class PythonExecTool(_RuntimeTool, BaseTool):
    """Run a Python snippet in an isolated interpreter (opt-in)."""

    name: str = "run_python"
    description: str = (
        "Execute a short Python script and return stdout/stderr. Useful for calculations and "
        "data shaping. Disabled unless LLMTEAM_ALLOW_CODE_EXECUTION=true."
    )
    args_schema: type[BaseModel] = PythonInput

    def _run(self, code: str) -> str:
        s = self._settings()
        assert s.workspace_dir is not None
        return _dump(
            run_python(
                code,
                enabled=s.allow_code_execution,
                workspace=s.workspace_dir,
                timeout_s=s.code_exec_timeout_s,
                max_output_chars=s.code_exec_max_output_chars,
            )
        )


class RememberInput(BaseModel):
    content: str = Field(..., description="A durable fact, preference or decision to remember.")
    namespace: str = Field(default="default", description="Bucket, e.g. 'client-acme'.")


class RememberTool(_RuntimeTool, BaseTool):
    """Persist a durable note in long-term memory."""

    name: str = "remember"
    description: str = (
        "Store a durable fact or decision in long-term memory (SQLite). Use it for user "
        "preferences and conclusions that future runs should reuse."
    )
    args_schema: type[BaseModel] = RememberInput

    def _run(self, content: str, namespace: str = "default") -> str:
        store = cast(Store | None, self.store)
        if store is None:
            return _dump(ToolResult(tool="memory.write", ok=False, error="memory store unavailable"))
        note_id = store.add_note(content, namespace=namespace)
        return _dump(
            ToolResult(tool="memory.write", ok=True, summary=f"stored note #{note_id}", data={"id": note_id})
        )


class RecallInput(BaseModel):
    namespace: str = Field(default="default", description="Bucket to read from.")
    limit: int = Field(default=5, ge=1, le=20)


class RecallTool(_RuntimeTool, BaseTool):
    """Read the most recent long-term memory notes."""

    name: str = "recall"
    description: str = "Read recent long-term memory notes for a namespace."
    args_schema: type[BaseModel] = RecallInput

    def _run(self, namespace: str = "default", limit: int = 5) -> str:
        store = cast(Store | None, self.store)
        if store is None:
            return _dump(ToolResult(tool="memory.read", ok=False, error="memory store unavailable"))
        notes = store.recent_notes(namespace=namespace, limit=limit)
        return _dump(
            ToolResult(
                tool="memory.read",
                ok=True,
                summary=f"{len(notes)} note(s)",
                data={"notes": notes},
            )
        )


TOOL_CLASSES: dict[str, type[Any]] = {
    "web_search": WebSearchTool,
    "browse_page": BrowserTool,
    "run_browser_plan": BrowserPlanTool,
    "fetch_page": HttpFetchTool,
    "search_knowledge": KnowledgeTool,
    "read_file": ReadFileTool,
    "write_file": WriteFileTool,
    "run_python": PythonExecTool,
    "remember": RememberTool,
    "recall": RecallTool,
}


def build_tool(
    name: str,
    settings: Settings,
    *,
    store: Store | None = None,
    index: KnowledgeIndex | None = None,
) -> Any:
    """Instantiate a tool by name with the runtime context injected."""
    try:
        tool_cls = TOOL_CLASSES[name]
    except KeyError as exc:
        raise KeyError(f"unknown tool {name!r}; available: {sorted(TOOL_CLASSES)}") from exc
    return tool_cls(settings=settings, store=store, index=index)


def build_tools(
    names: list[str],
    settings: Settings,
    *,
    store: Store | None = None,
    index: KnowledgeIndex | None = None,
) -> list[Any]:
    """Instantiate several tools, skipping the ones that cannot run in this environment."""
    built: list[Any] = []
    for name in names:
        if name in {"browse_page", "run_browser_plan"} and not browser_tools.browser_available():
            log.warning("tool.skipped", tool=name, reason="playwright not installed")
            continue
        built.append(build_tool(name, settings, store=store, index=index))
    return built


def tools_as_json(tools: list[Any]) -> str:
    """Serialise the tool catalogue for prompts, docs and the ``/v1/tools`` endpoint."""
    payload = [
        {
            "name": getattr(tool, "name", "unknown"),
            "description": getattr(tool, "description", ""),
            "args": list(getattr(tool.args_schema, "model_fields", {}) or {}),
        }
        for tool in tools
    ]
    return json.dumps(payload, indent=2)
