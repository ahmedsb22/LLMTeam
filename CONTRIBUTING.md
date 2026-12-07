# Contributing to LLMTeam

Thanks for taking the time to contribute. This document is deliberately short: it describes the
loop we actually use.

## Development setup

```bash
git clone https://github.com/ahmedsb22/LLMTeam.git
cd LLMTeam
uv venv && uv pip install -e ".[dev]"
cp .env.example .env          # add your model key
uv run pytest -q
```

Optional browser tooling:

```bash
uv pip install -e ".[browser]"
llmteam browser install       # downloads Chromium into ./.playwright-browsers
```

## Definition of done

A change is ready when:

1. `ruff check src tests` passes.
2. `mypy` passes on `src/llmteam`.
3. `pytest` passes and new behaviour has a test that fails without your change.
4. Documentation is updated when a setting, command, endpoint or tool changes.
5. No secret, token or customer datum is committed — CI fails on detected credentials.

## Commit convention

[Conventional Commits](https://www.conventionalcommits.org/):

```
feat(browser): support file uploads in automation plans
fix(guardrails): treat uppercase scheme in URL allowlist
docs(architecture): clarify review loop
test(eval): cover dangling citations
```

## Adding a tool

1. Implement a pure function in `src/llmteam/tools/` returning `ToolResult`.
2. Add a typed `BaseTool` adapter in `src/llmteam/tools/registry.py` and register it in
   `TOOL_CLASSES`.
3. Assign it to an agent in `TOOLSETS` (`src/llmteam/crew/agents.py`) — only if the agent needs it.
4. Document it in `documentation/04-agents-and-tools.md`.
5. Add a test that exercises the failure path (missing dependency, bad input, blocked host).

## Adding an agent

Agents live in `ROLES` and `TOOLSETS`. Give it a narrow mandate, the smallest toolset that lets it
succeed, and a task with an explicit `expected_output`. Broad mandates and shared toolsets are the
main cause of flaky multi-agent systems.

## Reporting bugs

Include the run id (`llmteam runs`), the settings that matter (`llmteam doctor`), and the log lines
around the failure. Never paste API keys — redact them.
