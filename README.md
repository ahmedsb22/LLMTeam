# LLMTeam

**A production-grade multi-agent research platform built on CrewAI — cited reports, real browser
automation, deterministic guardrails, and an API you can put behind a paywall.**

[![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue)](https://www.python.org)
[![CrewAI](https://img.shields.io/badge/CrewAI-1.x-ff6b6b)](https://github.com/crewAIInc/crewAI)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-107%20passing-brightgreen)](tests/)
[![Types](https://img.shields.io/badge/mypy-clean-blue)](pyproject.toml)
[![Docs](https://img.shields.io/badge/docs-14%20chapters-informational)](documentation/README.md)

---

## What it does

You give it a question. Five specialist agents plan, research the web with a real browser, cross-check
the evidence, write an executive report, and have it rejected if it is not properly cited.

```text
$ llmteam run "What the EU AI Act requires from LLM vendors" --audience "compliance leads"

┌─ Run eu-ai-act-obligations…-1765118400 ─────────────────────┐
│ status     succeeded                                        │
│ duration   112000 ms                                        │
│ tokens     18450 in / 3120 out                              │
│ cost       $0.0046                                          │
│ notes      editor quality score: 8.4/10                     │
│            citation coverage 100%                           │
└─────────────────────────────────────────────────────────────┘
```

The output is a `ResearchReport`: executive summary, key findings with confidence and source URLs,
risks, next steps, and the full Markdown. Every run is persisted with its metrics and an audit trail.

---

## Why this is different from a demo

| Most agent demos | LLMTeam |
| --- | --- |
| One agent, ten tools, one long prompt | Five narrow agents with least-privilege toolsets |
| Free-text output | `output_pydantic` schemas + deterministic guardrail with retries |
| "It looked right" | Citation coverage gate, PII redaction, secret scanning |
| `print()` debugging | Structured JSON logs, Prometheus metrics, `run.json` per run |
| Browser automation via screen coordinates | Playwright: headless, container-safe, cross-platform |
| No tests | 107 tests, offline, no provider key required |
| No quality gate | Deterministic rubric + golden set ready for CI |

---

## Architecture

```mermaid
flowchart LR
    CLI["CLI"] --> CORE["Orchestration core"]
    API["FastAPI"] --> CORE
    CORE --> CREW["Crew: 5 agents, 5 tasks"]
    CREW --> TOOLS["Tools: search, browser, HTTP, RAG, files"]
    TOOLS --> CREW
    CORE --> GUARD["Guardrails: injection, PII, citations"]
    GUARD --> OUT["Cited report + run record + artifacts"]
```

Full diagrams (context, layers, sequence, state, ER, deployment): **[documentation/diagrams.md](documentation/diagrams.md)**.

### The five agents

| Agent | Job | Tools |
| --- | --- | --- |
| **Planner** | Sub-questions, queries, falsification criteria | knowledge base, memory |
| **Researcher** | Primary evidence with URLs | `web_search`, `fetch_page`, `browse_page` |
| **Analyst** | Deduplicate, reconcile, score confidence | browser plans, `run_python`, knowledge |
| **Writer** | Answer-first report in the requested language | sandboxed files |
| **Editor** | Approve, reject or correct | knowledge base, files |

The process is a deterministic sequential DAG — not agents chatting. That is what makes runs
reproducible and cheap to debug.

---

## Quickstart

```bash
git clone https://github.com/ahmedsb22/LLMTeam.git
cd LLMTeam

uv venv
uv pip install -e ".[dev]"

cp .env.example .env      # set LLMTEAM_LLM_API_KEY (any OpenAI-compatible provider)

uv run llmteam doctor                                    # check the wiring
uv run llmteam run "Agent observability patterns" --dry-run   # free: no provider call
uv run llmteam run "Agent observability patterns" --output report.md
```

Optional browser automation:

```bash
uv pip install -e ".[browser]"
uv run llmteam browser install   # Chromium → ./.playwright-browsers (inside the repo)
uv run llmteam browser check
```

Nothing is installed globally: the virtualenv, Chromium, runs and screenshots all live in the
repository directory.

### Docker

```bash
cp .env.example .env
docker compose up --build          # API on http://localhost:8000
```

---

## CLI

```bash
llmteam run TOPIC [--audience …] [--language fr] [--depth deep] [--url …] [--must …] [-o report.md]
llmteam flow TOPIC                     # intake → research → quality gate → publish
llmteam doctor                         # environment, credentials, browser, directories
llmteam tools                          # every tool with its arguments
llmteam serve --port 8000              # HTTP API
llmteam eval [--live] [--threshold 7]  # deterministic quality scoring
llmteam show RUN_ID                    # a stored run record and its report
llmteam runs --limit 20
llmteam browser install | browser check
```

Exit codes: `0` success · `1` run failed · `2` configuration error · `3` guardrail rejection.

---

## API

```bash
curl -s -X POST localhost:8000/v1/runs \
  -H "Authorization: Bearer $LLMTEAM_KEY" \
  -H "Content-Type: application/json" \
  -d '{"topic":"Cost drivers of RAG at scale","audience":"engineering managers"}'
# → 202 {"run_id":"…","status":"queued"}

curl -s localhost:8000/v1/runs/<run_id> -H "Authorization: Bearer $LLMTEAM_KEY"
# → 200 {"status":"succeeded","report":{…},"metrics":{…}}
```

Endpoints: `/healthz`, `/readyz`, `/metrics` (Prometheus), `/v1/tools`, `/v1/runs`,
`/v1/runs/{id}`, `/docs`. Bearer auth and per-client rate limiting are built in. →
**[API reference](documentation/07-api-reference.md)**

---

## Tools

| Tool | What it gives the agents |
| --- | --- |
| `web_search` | DuckDuckGo by default (no key), Tavily or Webz.io adapters |
| `fetch_page` | Fast static HTTP fetch with SSRF protection and size caps |
| `browse_page` | Real headless Chromium for JavaScript-heavy pages |
| `run_browser_plan` | Multi-step workflows: goto, click, fill, press, select, wait, extract, screenshot, scroll |
| `search_knowledge` | BM25 retrieval over `knowledge/` — local RAG, no vector database |
| `read_file` / `write_file` | Sandboxed, extension-limited, traversal-proof |
| `run_python` | Isolated subprocess, disabled by default |
| `remember` / `recall` | Long-term memory in SQLite, namespaced |

**Why Playwright and not PyAutoGUI/PyWinAuto:** those drive the OS cursor and need an unlocked
desktop session — unusable in Docker, CI or any server. Playwright drives the browser protocol:
headless, cross-platform, deterministic selectors, parallel sessions. The trade-off and the escape
hatch for legacy Windows apps are documented in
**[documentation/05-browser-automation.md](documentation/05-browser-automation.md#why-not-pyautogui-or-pywinauto)**.

---

## Configuration

One settings object, environment-driven, validated with pydantic:

```dotenv
LLMTEAM_LLM_MODEL=openai/gpt-4o-mini
LLMTEAM_LLM_API_KEY=sk-...
LLMTEAM_SEARCH_PROVIDER=duckduckgo      # or tavily / webz / none
LLMTEAM_REQUIRE_CITATIONS=true
LLMTEAM_MIN_CITATION_COVERAGE=0.6
LLMTEAM_API_KEYS=change-me              # bearer tokens for the API
```

Works with any OpenAI-compatible endpoint: OpenAI, Azure, OpenRouter, Groq, Together, vLLM, LM
Studio, Ollama. Every variable is documented in
**[documentation/03-configuration.md](documentation/03-configuration.md)** and `.env.example`.

---

## Quality and safety

- **Input guardrails** — prompt-injection screening, size limits, embedded-secret detection, PII
  redaction before any provider call.
- **Tool guards** — SSRF protection after DNS resolution, domain allowlists, path sandboxing,
  extension allowlists, output caps.
- **Output guardrails** — schema validation, minimum two sources, citation coverage threshold,
  secret scan; the task is retried, then the run fails loudly.
- **Evaluation** — deterministic rubric (grounding 40%, structure 25%, specificity 20%, concision
  15%) with a versioned golden set, runnable in CI without a key.
- **Observability** — JSON logs with `run_id`, Prometheus metrics, `run.json` audit trail, telemetry
  off unless you opt in.

Details: **[security](documentation/10-security-and-compliance.md)** ·
**[evaluation](documentation/09-evaluation-and-observability.md)**

---

## Project structure

```text
LLMTeam/
├── src/llmteam/
│   ├── crew/            agents, tasks, crew assembly, Flow pipeline
│   ├── tools/           search, browser, HTTP, files, Python, memory + CrewAI adapters
│   ├── api/             FastAPI app and schemas
│   ├── eval/            rubric + harness + golden set
│   ├── guardrails.py    injection, PII, secrets, citation validation
│   ├── retrieval.py     BM25 knowledge index
│   ├── memory.py        SQLite store (runs + notes)
│   ├── config.py        pydantic settings
│   ├── cli.py           Typer commands
│   └── runner.py        background run manager
├── tests/               107 tests, no network, no provider
├── documentation/       14 chapters + Mermaid diagrams
├── knowledge/           RAG corpus (house style, glossary)
├── examples/            quickstart, browser, custom crew, Flow
├── .github/workflows/   CI: lint, types, tests, package, container
├── Dockerfile           slim, non-root, healthcheck
└── docker-compose.yml   API + volumes + limits
```

---

## Development

```bash
uv run ruff check src tests     # lint
uv run mypy                     # types
uv run pytest -q                # 107 tests, offline
make check                      # all three
```

The test suite makes **no network calls and needs no API key** — browser tools are covered through
their validation and failure paths, and the provider is stubbed.

---

## Documentation

| # | Chapter | # | Chapter |
| --- | --- | --- | --- |
| 01 | [Architecture](documentation/01-architecture.md) | 08 | [CLI reference](documentation/08-cli-reference.md) |
| 02 | [Installation](documentation/02-installation.md) | 09 | [Evaluation and observability](documentation/09-evaluation-and-observability.md) |
| 03 | [Configuration](documentation/03-configuration.md) | 10 | [Security and compliance](documentation/10-security-and-compliance.md) |
| 04 | [Agents and tools](documentation/04-agents-and-tools.md) | 11 | [Commercialisation](documentation/11-commercialization.md) |
| 05 | [Browser automation](documentation/05-browser-automation.md) | 12 | [Troubleshooting](documentation/12-troubleshooting.md) |
| 06 | [Orchestration and Flows](documentation/06-orchestration-and-flows.md) | 13 | [Contributing and releasing](documentation/13-contributing-and-releasing.md) |
| 07 | [API reference](documentation/07-api-reference.md) | 14 | [Guide en français](documentation/14-guide-francais.md) |

All diagrams: [documentation/diagrams.md](documentation/diagrams.md).

---

## Status and scope

Ready to deploy as a single-node service: typed, tested, containerised, documented, with an API,
auth, quotas, metrics and an audit trail. Honest gaps before a multi-tenant B2B contract: SSO,
per-tenant isolation, a durable queue and usage metering — all additive, listed with effort
estimates in [documentation/11-commercialization.md](documentation/11-commercialization.md#2-what-is-deliberately-missing-and-what-to-charge-for).

Not in scope by design: CAPTCHA solving, 2FA automation, desktop GUI automation, and any promise
that a generated report is *correct* rather than *cited, reproducible and reviewable*.

---

## License

MIT — see [LICENSE](LICENSE). Security policy: [SECURITY.md](SECURITY.md). Contributing:
[CONTRIBUTING.md](CONTRIBUTING.md). Changelog: [CHANGELOG.md](CHANGELOG.md).
