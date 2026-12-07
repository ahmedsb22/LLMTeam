# 03 — Configuration

All configuration is environment-driven and validated by a single pydantic model,
`llmteam.config.Settings`. There is no hidden config file and no global mutable state: the same code
runs on a laptop, in CI and in a container.

---

## 1. Precedence

```mermaid
flowchart LR
    A["Process environment<br/>LLMTEAM_*"] --> D["Settings"]
    B[".env in the working directory"] --> D
    C["Code defaults"] --> D
    D --> V["Validation + path resolution"]
    V --> E["Explicit overrides<br/>Settings(base_dir=...)"]
```

1. Values passed directly to `Settings(...)` in code win.
2. Then `LLMTEAM_*` environment variables.
3. Then `.env` in the working directory.
4. Then defaults.

List-typed settings accept both CSV and JSON:

```dotenv
LLMTEAM_API_KEYS=key-one,key-two
LLMTEAM_BROWSER_ALLOWED_DOMAINS=["example.org", "docs.example.org"]
```

---

## 2. Model provider

| Variable | Default | Purpose |
| --- | --- | --- |
| `LLMTEAM_LLM_MODEL` | `openai/gpt-4o-mini` | LiteLLM-style id: `provider/model` |
| `LLMTEAM_LLM_API_KEY` | – | Falls back to `OPENAI_API_KEY`, then `LLM_API_KEY` |
| `LLMTEAM_LLM_BASE_URL` | – | OpenAI-compatible gateway; falls back to `OPENAI_BASE_URL` |
| `LLMTEAM_LLM_TEMPERATURE` | `0.2` | Low on purpose: research wants reproducibility |
| `LLMTEAM_LLM_MAX_TOKENS` | `2048` | Per completion |
| `LLMTEAM_LLM_TIMEOUT_S` | `120` | Per request |
| `LLMTEAM_LLM_MAX_RETRIES` | `2` | Provider-level retries |
| `LLMTEAM_FALLBACK_MODEL` | – | Secondary model, used when the primary degrades |

Provider recipes:

| Provider | Model id | Extra |
| --- | --- | --- |
| OpenAI | `openai/gpt-4o-mini` | key only |
| Azure OpenAI | `azure/<deployment>` | set `LLMTEAM_LLM_BASE_URL` to the deployment endpoint |
| OpenRouter | `openrouter/<vendor>/<model>` | base URL `https://openrouter.ai/api/v1` |
| Groq | `groq/llama-3.3-70b-versatile` | key only |
| Together | `together_ai/<model>` | key only |
| vLLM / LM Studio | `openai/<served-model-name>` | base URL of the server, any non-empty key |
| Ollama | `ollama/llama3.1` | base URL `http://localhost:11434` |

Model choice guidance:

- **Reasoning-heavy briefs** (regulatory analysis, due diligence): a strong model. The editor task
  is where quality is won or lost.
- **High-volume briefs**: a small fast model plus `depth=fast`, and keep `max_sources` low.
- **Data cannot leave the premises**: vLLM or Ollama; everything else in the stack already runs
  locally.

---

## 3. Web search

| Variable | Default | Purpose |
| --- | --- | --- |
| `LLMTEAM_SEARCH_PROVIDER` | `duckduckgo` | `duckduckgo`, `tavily`, `webz`, `none` |
| `LLMTEAM_SEARCH_API_KEY` | – | Required for `tavily` and `webz` |
| `LLMTEAM_SEARCH_MAX_RESULTS` | `8` | Hard cap per query |
| `LLMTEAM_SEARCH_REGION` | `wt-wt` | DuckDuckGo region code |
| `LLMTEAM_SEARCH_TIMEOUT_S` | `20` | Per query |

`duckduckgo` needs no account, which is why it is the default. `tavily` gives better snippets and
an SLA; `webz` is news-specific. `none` disables search — the researcher then relies on seed URLs
and the knowledge base, which is a legitimate air-gapped configuration.

---

## 4. Browser automation

| Variable | Default | Purpose |
| --- | --- | --- |
| `LLMTEAM_BROWSER_ENABLED` | `true` | Master switch for both browser tools |
| `LLMTEAM_BROWSER_HEADLESS` | `true` | Set `false` only for local debugging |
| `LLMTEAM_BROWSER_TIMEOUT_S` | `30` | Navigation and selector timeout |
| `LLMTEAM_BROWSER_MAX_CHARS` | `12000` | Text returned to the model (cost control) |
| `LLMTEAM_BROWSER_MAX_PAGES` | `6` | Budget hint for the researcher |
| `LLMTEAM_BROWSER_ALLOWED_DOMAINS` | empty | Suffix allowlist; empty = any public domain |
| `LLMTEAM_BROWSER_BLOCK_PRIVATE_NETWORKS` | `true` | Reject private/loopback/metadata addresses |
| `LLMTEAM_BROWSER_USER_AGENT` | `LLMTeam/1.0` | Identify yourself politely |

**Do not disable `BLOCK_PRIVATE_NETWORKS` on a server that can reach internal services.** It is the
SSRF control; see [10 Security](10-security-and-compliance.md).

---

## 5. Orchestration and quality

| Variable | Default | Purpose |
| --- | --- | --- |
| `LLMTEAM_MAX_RPM` | `60` | Requests per minute to the provider |
| `LLMTEAM_MAX_ITERATIONS` | `12` | ReAct iterations per agent |
| `LLMTEAM_REVIEW_ROUNDS` | `1` | Extra revision rounds in the Flow |
| `LLMTEAM_REQUIRE_CITATIONS` | `true` | Fail reports without citations |
| `LLMTEAM_MIN_CITATION_COVERAGE` | `0.6` | Share of findings that must carry a URL |
| `LLMTEAM_HUMAN_APPROVAL` | `false` | Pause for an operator before publishing |

Raising `MAX_ITERATIONS` increases thoroughness and cost roughly linearly. `MIN_CITATION_COVERAGE`
below 0.5 makes the editor's job meaningless; above 0.9 small reports fail constantly because a
single finding legitimately has no public source.

---

## 6. Guardrails

| Variable | Default | Purpose |
| --- | --- | --- |
| `LLMTEAM_MAX_INPUT_CHARS` | `8000` | Reject oversized briefs |
| `LLMTEAM_REDACT_PII` | `true` | Mask emails, phones, IBANs, card numbers |
| `LLMTEAM_BLOCK_PROMPT_INJECTION` | `true` | Reject instruction-hijacking patterns |

Guardrails are code, not prompts: they run before the first token is spent and after the last one,
and their outcome is recorded in `RunRecord.guardrail_notes`.

---

## 7. Code execution

| Variable | Default | Purpose |
| --- | --- | --- |
| `LLMTEAM_ALLOW_CODE_EXECUTION` | `false` | Opt-in for `run_python` |
| `LLMTEAM_CODE_EXEC_TIMEOUT_S` | `10` | Wall clock per snippet |
| `LLMTEAM_CODE_EXEC_MAX_OUTPUT_CHARS` | `4000` | stdout/stderr cap |

This is a convenience sandbox, not a security boundary. If you must run model-authored code from
untrusted users, run the whole worker in a disposable container with no network.

---

## 8. HTTP API

| Variable | Default | Purpose |
| --- | --- | --- |
| `LLMTEAM_API_HOST` | `127.0.0.1` | Bind address |
| `LLMTEAM_API_PORT` | `8000` | Port |
| `LLMTEAM_API_KEYS` | empty | Comma-separated bearer tokens; empty = open |
| `LLMTEAM_RATE_LIMIT_PER_MINUTE` | `30` | Per token/IP sliding window; `0` disables |
| `LLMTEAM_CORS_ORIGINS` | `http://localhost:3000` | Allowed browser origins |

`GET /readyz` reports `auth_enabled`, so a misconfigured deployment is visible without reading
logs.

---

## 9. Observability

| Variable | Default | Purpose |
| --- | --- | --- |
| `LLMTEAM_LOG_LEVEL` | `INFO` | `DEBUG`…`CRITICAL` |
| `LLMTEAM_LOG_JSON` | `true` | JSON for machines, console renderer for humans |
| `LLMTEAM_TELEMETRY_ENABLED` | `false` | Opt in to CrewAI tracing / OTel export |

Telemetry is **off by default** and requires an explicit opt-in, which is what a customer's
security review will ask for.

---

## 10. Storage paths

| Variable | Default | Purpose |
| --- | --- | --- |
| `LLMTEAM_BASE_DIR` | working directory | Root for the paths below |
| `LLMTEAM_WORKSPACE_DIR` | `<base>/workspace` | Sandbox for the file tools |
| `LLMTEAM_RUNS_DIR` | `<base>/runs` | Run records, reports, SQLite |
| `LLMTEAM_ARTIFACTS_DIR` | `<base>/artifacts` | Screenshots, exports |
| `LLMTEAM_KNOWLEDGE_DIR` | `<base>/knowledge` | RAG corpus |

All paths are resolved and created at startup. Relative values are resolved against
`LLMTEAM_BASE_DIR`, never against the caller's shell.

---

## 11. Inspecting the effective configuration

```bash
uv run llmteam doctor            # human-readable checks
uv run python -c "from llmteam.config import get_settings; import json; print(json.dumps(get_settings().redacted(), indent=2))"
```

`redacted()` replaces secrets with `***` and reports how many API keys are configured — safe to
paste into a ticket.

---

## 12. Typical profiles

**Laptop demo**

```dotenv
LLMTEAM_LLM_MODEL=openai/gpt-4o-mini
LLMTEAM_SEARCH_PROVIDER=duckduckgo
LLMTEAM_LOG_JSON=false
```

**Production API**

```dotenv
LLMTEAM_LLM_MODEL=openai/gpt-4o
LLMTEAM_SEARCH_PROVIDER=tavily
LLMTEAM_SEARCH_API_KEY=tvly-...
LLMTEAM_API_KEYS=${PROD_KEY}
LLMTEAM_RATE_LIMIT_PER_MINUTE=60
LLMTEAM_BROWSER_ALLOWED_DOMAINS=eur-lex.europa.eu,ec.europa.eu
LLMTEAM_MIN_CITATION_COVERAGE=0.75
LLMTEAM_LOG_JSON=true
LLMTEAM_TELEMETRY_ENABLED=false
```

**Air-gapped**

```dotenv
LLMTEAM_LLM_MODEL=ollama/llama3.1
LLMTEAM_LLM_BASE_URL=http://localhost:11434
LLMTEAM_LLM_API_KEY=ollama
LLMTEAM_SEARCH_PROVIDER=none
LLMTEAM_BROWSER_ENABLED=false
```

In that profile the crew still produces reports from `knowledge/` and any seed URLs you pass with
`--url`; it simply cannot reach the public web.
