# 13 — Contributing and releasing

The engineering contract: how to change the code, what CI enforces, and how a release is cut.

---

## 1. Local loop

```bash
uv venv
uv pip install -e ".[dev]"
cp .env.example .env

uv run ruff check src tests examples --fix
uv run mypy
uv run pytest -q
```

Or with make:

```bash
make install
make check        # lint + typecheck + test
```

Nothing in the test suite calls a provider or the network. If your change requires either, it is
integration territory: mark it `@pytest.mark.integration` and keep it out of the default run.

---

## 2. What CI enforces

```mermaid
flowchart LR
    PR["Pull request"] --> L["Ruff"]
    PR --> M["mypy"]
    PR --> T["pytest 3.11 / 3.12 / 3.13<br/>coverage ≥ 60%"]
    PR --> B["uv build + wheel smoke test"]
    PR --> D["docker build"]
    L --> G{"all green?"}
    M --> G
    T --> G
    B --> G
    D --> G
    G -->|yes| R["Review + merge"]
    G -->|no| F["Fix"]
```

Defined in `.github/workflows/ci.yml`. The container job exists because a Dockerfile that breaks is
usually discovered by a customer.

---

## 3. Code rules

- **Typed.** `disallow_untyped_defs` is on for `src/`. Public functions get annotations.
- **No `print`.** Use `llmteam.logging.get_logger`; the CLI uses Rich for user-facing output.
- **Errors are types.** Raise from `llmteam/errors.py`; never `raise Exception`.
- **Tools return results.** Expected failures become `ToolResult(ok=False, error=...)`.
- **No global state.** Settings are injected; `get_settings()` is the only singleton and it is
  cache-clearable for tests.
- **Tests use `tmp_path`.** No test writes into the repository.

### Adding a setting

1. Add the field to `Settings` with a default and a comment.
2. Add the row to `.env.example`.
3. Document it in `documentation/03-configuration.md`.
4. Add a test if it changes behaviour.

### Adding a dependency

Justify it in the pull request. Runtime dependencies are limited on purpose — the current tree is
heavy because CrewAI is heavy, and every addition is paid by every user.

---

## 4. Commit and PR conventions

Conventional Commits: `feat`, `fix`, `docs`, `test`, `refactor`, `chore`, `perf`, `ci`, scoped by
subsystem (`crew`, `tools`, `api`, `cli`, `guardrails`, `eval`, `docs`, `build`).

A PR should state: what changed, why, how it was verified, and what could break. Link the issue.

---

## 5. Versioning

Semantic Versioning on the public surface: `__version__`, CLI commands and flags, environment
variable names, HTTP routes and response fields, tool names and argument names.

| Change | Bump |
| --- | --- |
| New tool, new endpoint, new optional setting | minor |
| Behaviour change in a guardrail or default | minor, described in the changelog |
| Renamed setting, changed response shape, removed tool | major |
| Bug fix, docs, performance | patch |

CrewAI's own API moves; the `pyproject` constraint is `>=0.130,<2` and the tested version is noted
in the docs. If upstream breaks something, pin and open an issue rather than silently adapting.

---

## 6. Release checklist

```bash
# 1. Green
uv run ruff check src tests && uv run mypy && uv run pytest -q

# 2. Changelog
#    Move "Unreleased" to the new version; keep entries user-facing.

# 3. Version bump
#    pyproject.toml [project].version
#    src/llmteam/__init__.py __version__
#    CITATION.cff version + date-released
#    CHANGELOG.md link at the bottom

# 4. Build and verify
uv build
uv venv /tmp/release-check && uv pip install dist/*.whl
llmteam --help && llmteam doctor || true

# 5. Tag and publish
git tag -a v1.0.0 -m "LLMTeam 1.0.0"
git push origin v1.0.0
# then attach dist/* to the GitHub release
```

Post-release:

- [ ] `docker build` from the tag.
- [ ] `llmteam eval` on the released artefact.
- [ ] Announce with the changelog section, not a summary of it.

---

## 7. Maintainer notes

- Keep the golden set stable; changing it invalidates historical scores.
- Review a sample of real reports weekly — the rubric cannot see tone or usefulness.
- Watch the upstream CrewAI release notes; the guardrail and Flow APIs are the most volatile parts
  of the integration and both are isolated in `crew/`.
- Do not add an agent without removing something else from its toolset. Scope creep is the failure
  mode of multi-agent systems.
