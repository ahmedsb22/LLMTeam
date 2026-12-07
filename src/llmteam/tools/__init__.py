"""Tool implementations.

Each tool is a plain Python function returning :class:`llmteam.models.ToolResult`, so it can be
unit-tested without an LLM. :mod:`llmteam.tools.registry` adapts them to CrewAI's ``BaseTool``.
"""

from __future__ import annotations

from llmteam.tools.browser import BrowserSession, browser_available
from llmteam.tools.files import list_workspace, read_workspace_file, write_workspace_file
from llmteam.tools.http import fetch_url
from llmteam.tools.python_exec import run_python
from llmteam.tools.search import search_web

__all__ = [
    "BrowserSession",
    "browser_available",
    "fetch_url",
    "list_workspace",
    "read_workspace_file",
    "run_python",
    "search_web",
    "write_workspace_file",
]
