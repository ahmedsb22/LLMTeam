# 02 — Installation

Three supported paths: a local virtual environment (recommended for development), a container
(recommended for servers), and a wheel install (for embedding in another project).

---

## 1. Requirements

| Requirement | Minimum | Notes |
| --- | --- | --- |
| Python | 3.11 | 3.11, 3.12 and 3.13 are tested in CI |
| RAM | 1 GB | 2 GB if you enable the browser |
| Disk | 600 MB | CrewAI's dependency tree; +500 MB with Chromium |
| Model access | an API key | Any OpenAI-compatible endpoint, including a local Ollama |
| Network | outbound HTTPS | For the provider, search and target pages |

No database, no broker, no vector store, no Docker required for local use.

---

## 2. Local install (uv — recommended)

```bash
git clone https://github.com/ahmedsb22/LLMTeam.git
cd LLMTeam

uv venv                       # creates ./.venv inside the repository
uv pip install -e ".[dev]"    # package + test and lint tooling

cp .env.example .env          # then edit .env and set LLMTEAM_LLM_API_KEY
```

Everything — the virtualenv, Playwright's Chromium, run records, screenshots — stays inside the
repository directory. Nothing is installed globally.

Verify:

```bash
uv run llmteam doctor
uv run pytest -q
```

### Without uv

```bash
python -m venv .venv
source .venv/bin/activate         # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

---

## 3. Configure the model

The only mandatory setting is a model and its key.

```dotenv
LLMTEAM_LLM_MODEL=openai/gpt-4o-mini
LLMTEAM_LLM_API_KEY=sk-...
```

Common alternatives:

```dotenv
# OpenRouter
LLMTEAM_LLM_MODEL=openrouter/openai/gpt-4o-mini
LLMTEAM_LLM_API_KEY=sk-or-v1-...
LLMTEAM_LLM_BASE_URL=https://openrouter.ai/api/v1

# Groq (very fast, cheap for research loops)
LLMTEAM_LLM_MODEL=groq/llama-3.3-70b-versatile
LLMTEAM_LLM_API_KEY=gsk_...

# Local, no key required and no data leaving the machine
LLMTEAM_LLM_MODEL=ollama/llama3.1
LLMTEAM_LLM_BASE_URL=http://localhost:11434
LLMTEAM_LLM_API_KEY=ollama
```

`LLMTEAM_LLM_API_KEY` falls back to `OPENAI_API_KEY`, and `LLMTEAM_LLM_BASE_URL` to
`OPENAI_BASE_URL`, so an existing environment usually works unchanged.

---

## 4. Install the browser (optional but recommended)

Browser automation is an extra, because most deployments do not need a 500 MB Chromium.

```bash
uv pip install -e ".[browser]"
uv run llmteam browser install      # downloads Chromium into ./.playwright-browsers
uv run llmteam browser check        # launches it once, then closes
```

`llmteam browser install` sets `PLAYWRIGHT_BROWSERS_PATH` to `.playwright-browsers/` inside the
repository. If you prefer the global cache, run `playwright install chromium` yourself.

Without Chromium, the two browser tools are **skipped** at crew construction (a warning is logged)
and the rest of the pipeline still works with `fetch_page`.

---

## 5. Docker

```bash
cp .env.example .env               # fill in the key
docker compose up --build          # API on http://localhost:8000

# With browser automation inside the image (~500 MB larger):
docker build -t llmteam:browser --build-arg WITH_BROWSER=true .
docker run --rm -p 8000:8000 --env-file .env llmteam:browser
```

The image runs as an unprivileged user (`uid 10001`), exposes a `/healthz` healthcheck and writes to
`/app/runs`, `/app/artifacts`, `/app/workspace` — mount them as volumes to keep data across
restarts.

---

## 6. Verify the installation

```bash
# 1. Wiring only: builds the crew, calls no provider, costs nothing
uv run llmteam run "Agent observability patterns" --dry-run

# 2. Real run, small scope
uv run llmteam run "What the EU AI Act requires from LLM vendors" --depth fast

# 3. Inspect what happened
uv run llmteam runs
uv run llmteam show <run_id>

# 4. HTTP surface
uv run llmteam serve --port 8000
curl -s localhost:8000/healthz
```

Expected `doctor` output on a healthy install:

```
┌─ LLMTeam 1.0.0 — environment ────────────────────────────┐
│ Python >= 3.11   ok        3.12.11                       │
│ crewai installed ok        1.15.50                       │
│ model credentials ok       openai/gpt-4o-mini            │
│ search provider  ok        duckduckgo                    │
│ playwright       ok        installed                     │
│ chromium build   ok        .../.playwright-browsers      │
└──────────────────────────────────────────────────────────┘
Ready.
```

---

## 7. Uninstall

Everything lives in one directory:

```bash
deactivate            # if a venv is active
cd ..
rm -rf LLMTeam        # removes the venv, browsers, runs and artefacts too
```

Nothing was written to `~/.local`, `~/.config` or a system Python. The only exception is the
`uv` cache in your home directory, which is shared tooling rather than project data.

---

## 8. Platform notes

| Platform | Note |
| --- | --- |
| **Linux** | If Playwright reports missing shared libraries: `playwright install-deps chromium` (needs root once). |
| **macOS** | Nothing special. Apple Silicon wheels are published for every dependency. |
| **Windows** | Use Git Bash or PowerShell. The CLI reconfigures stdout to UTF-8 because CrewAI prints emoji and the default console code page is cp1252. |
| **WSL2** | Works; Chromium runs headless without an X server. |
| **CI** | Use the `test` job in `.github/workflows/ci.yml` as the reference: no provider key needed. |

---

## Next

- [03 Configuration](03-configuration.md) — every setting, with tuning guidance.
- [12 Troubleshooting](12-troubleshooting.md) — if `doctor` complains.
