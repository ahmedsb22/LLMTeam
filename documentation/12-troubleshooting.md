# 12 — Troubleshooting

Start with `llmteam doctor`. It checks the five things that cause 90% of failures: Python version,
CrewAI import, model credentials, writable directories and the browser.

---

## 1. Installation

| Symptom | Cause | Fix |
| --- | --- | --- |
| `ModuleNotFoundError: llmteam` | package not installed in the active env | `uv pip install -e ".[dev]"` |
| `error: Readme file does not exist: README.md` | building without the repo root | Build from the repository root |
| `No module named venv` / broken venv | half-installed Python | `uv venv --python 3.12` then reinstall |
| `DataError: No matching distribution` on Python 3.14 | pre-release interpreter | Use 3.11–3.13 (`pyproject` requires `<3.14`) |
| `mypy: Type statement is only supported in Python 3.12` | old `python_version` in mypy config | Keep `python_version = "3.12"` |

---

## 2. Provider and model

| Symptom | Cause | Fix |
| --- | --- | --- |
| `ConfigurationError: No model credentials configured` | key missing | Set `LLMTEAM_LLM_API_KEY` or `OPENAI_API_KEY` |
| `AuthenticationError` from the provider | wrong key/base URL pair | Check `LLMTEAM_LLM_BASE_URL` matches the key's issuer |
| `model not found` | wrong id format | Use `provider/model`, e.g. `openai/gpt-4o-mini` |
| `openai.NotFoundError` for a custom gateway | missing `/v1` in the base URL | `https://gateway.example.com/v1` |
| Runs take minutes and end in `failed` | provider timeout | Raise `LLMTEAM_LLM_TIMEOUT_S`, lower `LLMTEAM_MAX_ITERATIONS` |
| `429` from the provider | rate limit | Lower `LLMTEAM_MAX_RPM` |
| Everything is refused by a corporate proxy | no proxy support in the container | Set `HTTPS_PROXY` in the environment; httpx and Playwright honour it |

Local Ollama sanity check:

```bash
curl -s http://localhost:11434/api/tags | head
# then
LLMTEAM_LLM_MODEL=ollama/llama3.1 LLMTEAM_LLM_BASE_URL=http://localhost:11434 \
LLMTEAM_LLM_API_KEY=ollama llmteam run "test topic" --depth fast
```

---

## 3. CrewAI behaviour

| Symptom | Cause | Fix |
| --- | --- | --- |
| Interactive `View trace? [y/N]` blocks a pipeline | CrewAI trace consent prompt | `CREWAI_TRACING_ENABLED=false` — LLMTeam sets it on import; do not unset it |
| `ValidationError ... i18n` | passing `i18n=None` to `Agent` | Not applicable any more; `agents.py` omits it |
| `Value error, If return type is annotated, it must be Tuple[bool, Any]` | guardrail return annotation is a string (PEP 563) | Leave the annotation off, as `crew/tasks.py` does |
| `listen condition 'x' references the handler name 'x'` | Flow listener label equals its method name | Rename the method (`revision_round`, `publish_report`) |
| Emoji mangled on Windows | cp1252 console | LLMTeam reconfigures stdout to UTF-8 in `env.py`; ensure you import the package first |

---

## 4. Browser automation

| Symptom | Cause | Fix |
| --- | --- | --- |
| `Playwright is not installed` | extra missing | `uv pip install -e ".[browser]"` |
| `Chromium is not available` | browser binary missing | `llmteam browser install` |
| `host resolves to a non-public address` | SSRF guard | Use a public host, or disable the guard knowingly |
| `navigation failed: Timeout` | slow page | Raise `LLMTEAM_BROWSER_TIMEOUT_S`; prefer `wait_for` over `wait` |
| `click failed: element is not visible` | overlay/cookie banner | Add a `click` on the banner, or `wait_for` the overlay to disappear |
| Empty `text` | content behind JS/shadow DOM/iframe | Use a specific `selector`, or switch to `fetch_page` for static JSON |
| Chromium crashes in Docker | `/dev/shm` too small | Already handled with `--disable-dev-shm-usage`; also raise `shm_size` |
| Memory growth across runs | sessions not reused | One browser per worker; do not raise `max_workers` past RAM |

On Linux, missing shared libraries:

```bash
sudo playwright install-deps chromium
```

---

## 5. Search

| Symptom | Cause | Fix |
| --- | --- | --- |
| `0 result(s)` from DuckDuckGo | rate limiting or region filter | Retry, set `LLMTEAM_SEARCH_REGION`, or switch provider |
| `search_provider='tavily' requires an API key` | key missing | Set `LLMTEAM_SEARCH_API_KEY` |
| `web search is disabled` | `LLMTEAM_SEARCH_PROVIDER=none` | Expected in air-gapped mode; pass `--url` seeds |
| Search works, fetching fails | target blocks bots | Use `browse_page`, respect robots.txt |

---

## 6. Guardrails and quality

| Symptom | Cause | Fix |
| --- | --- | --- |
| `Input rejected: possible prompt injection` | brief contains instruction-like text | Rewrite the topic as a question |
| `Input rejected: input contains credentials` | a key pasted in the topic | Remove it; treat the key as compromised |
| `Report rejected by guardrail: citation coverage 40% is below the 60% threshold` | research produced few sources | Raise `max_sources`, lower `LLMTEAM_MIN_CITATION_COVERAGE` (and accept weaker grounding) |
| `The crew finished without a structured ResearchReport` | model returned prose the parser cannot map | Use a stronger model; check the editor's `final_markdown` in `run.json` |
| Reports feel thin | small model, `depth=fast` | Stronger model, `max_sources` up, `depth=deep` |
| Reports feel padded | no length constraint in the brief | Add `--must` items and set the audience precisely |

---

## 7. API

| Symptom | Cause | Fix |
| --- | --- | --- |
| `401 invalid or missing API key` | key missing or wrong | Send `Authorization: Bearer <token>` |
| `429 rate limit … exceeded` | sliding window full | Raise `LLMTEAM_RATE_LIMIT_PER_MINUTE` or back off |
| `404 unknown run id` | wrong id, or a different process/store | `GET /v1/runs` lists what this store knows |
| `readyz` shows `degraded` | directory not writable | Fix volume permissions or `LLMTEAM_RUNS_DIR` |
| Runs stay `queued` | workers busy | `RunManager(max_workers=…)`; check logs for a stuck crew |
| `CORS` errors from a browser | origin not allowed | Add it to `LLMTEAM_CORS_ORIGINS` |

---

## 8. Storage

| Symptom | Cause | Fix |
| --- | --- | --- |
| `sqlite3.OperationalError: database is locked` | concurrent writers on a network share | Keep SQLite on a local disk; move to Postgres for multi-node |
| Reports missing after restart | `runs/` not mounted | Mount it as a volume in Compose/Kubernetes |
| `SandboxViolation: path escapes the sandbox` | tool tried `..` or an absolute path | Expected; write under `workspace/` |

---

## 9. Getting help

Open an issue with:

```bash
uv run llmteam doctor
uv run llmteam runs --limit 5
# and the run.json of the failing run (guardrail notes included)
```

Redact keys before pasting. `Settings.redacted()` output is safe to share.
