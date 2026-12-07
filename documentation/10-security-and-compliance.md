# 10 — Security and compliance

LLMTeam executes model-generated instructions against the open web. That sentence is the threat
model. This page lists the controls, what they do and do not protect against, and how the system
maps onto the obligations a European buyer will ask about.

---

## 1. Trust boundaries

```mermaid
flowchart LR
    subgraph Untrusted["Untrusted"]
        U["User brief"]
        W["Web pages, snippets,<br/>search results"]
        M["Model output"]
    end

    subgraph Boundary["Boundary controls"]
        G1["Input guardrail<br/>injection, size, secrets"]
        G2["Tool guards<br/>SSRF, sandbox, allowlist"]
        G3["Output guardrail<br/>schema, citations, secrets"]
    end

    subgraph Trusted["Trusted"]
        C["Crew orchestration"]
        S[("SQLite + files")]
        A["API"]
    end

    U --> G1 --> C
    W --> G2 --> C
    C --> M --> G3 --> S
    A --> G1
```

Nothing crosses from "untrusted" to "trusted" without passing a deterministic check.

---

## 2. Controls

| # | Control | Implementation | Bypassable? |
| --- | --- | --- | --- |
| 1 | Prompt-injection screening | `guardrails.screen_input`, six regex families | Yes — regexes are a filter, not a proof. Layer 2 and 3 matter more. |
| 2 | Least-privilege tools | `TOOLSETS` in `crew/agents.py` | Only by editing code |
| 3 | SSRF protection | `_assert_public_host` after DNS resolution | Set `browser_block_private_networks=false` |
| 4 | Path sandboxing | `sandbox.safe_path` (traversal + symlink) | No |
| 5 | File extension allowlist | `tools/files.py` | No |
| 6 | Code execution isolation | `python -I`, scrubbed env, timeout, opt-in | Not a security boundary — use a container |
| 7 | PII redaction | `guardrails.redact_pii` before provider calls | Set `redact_pii=false` |
| 8 | Secret leak scan | `find_secrets` on output | No |
| 9 | Output schema validation | pydantic `output_pydantic` + guardrail | No |
| 10 | Citation coverage gate | `validate_report` | Configurable threshold |
| 11 | API auth | Bearer tokens, constant comparison over list membership | Disabled when `api_keys` empty |
| 12 | Rate limiting | Sliding window per token/IP | `0` disables |
| 13 | Cost ceilings | `max_rpm`, `max_iterations`, guardrail retries, Flow attempts | Configurable |
| 14 | Log hygiene | No secrets, `redacted()` dumps, no payload logging | No |
| 15 | Telemetry off by default | `env.bootstrap_environment` | Explicit opt-in |

### What is out of scope

- **A determined attacker with prompt access.** Injection filters reduce risk; they cannot
  eliminate it. The real containment is that the agents can only search, fetch, browse a sandboxed
  browser, read/write `workspace/`, and optionally run isolated Python.
- **Malicious model providers.** Output validation assumes the provider is honest but the model is
  fallible. A provider that fabricates tokens can still return plausible text — that is why
  citations are checked against the source list.
- **Multi-tenant isolation.** One process serves one configuration. Add per-tenant settings,
  quotas and credential separation before offering shared hosting.

---

## 3. Secrets

| Where | How |
| --- | --- |
| Development | `.env` (gitignored), `.env.example` documents the keys |
| CI | Repository secrets, injected as environment variables |
| Production | Secret manager, mounted at runtime; never baked into the image |
| Logs | Never logged; `Settings.redacted()` for diagnostics |
| Prompts | Never placed in a prompt or a browser plan |

CI should fail if a credential pattern is committed. `.gitignore` covers `.env`, `secrets/`,
`*.pem`, `*.key`; add a secret scanner (gitleaks, TruffleHog) to your pipeline for the rest.

---

## 4. Data protection (GDPR)

| Question a customer will ask | Answer in this codebase |
| --- | --- |
| What personal data is processed? | Whatever appears in the brief and the pages fetched. PII is redacted before provider calls (`redact_pii`). |
| Where is it stored? | Locally: `runs/`, `artifacts/`, SQLite. No third-party storage is used by default. |
| Who is the processor? | You, when you self-host. If you turn on telemetry, CrewAI becomes a sub-processor — that is why it is off by default. |
| Retention? | You control the directories; `runs/` can be pruned like any file store. |
| Right of erasure? | Delete the run directory and the row in `runs` by `run_id`. |
| Transfers outside the EU? | Only to the model provider you configure. Choose an EU-hosted endpoint for EU data. |

Recommended additions for a commercial deployment: per-tenant storage prefixes, signed audit export,
and a documented retention policy in the DPA.

---

## 5. EU AI Act orientation

LLMTeam is a **tool**, not a high-risk AI system in itself. If you build a product on top of it,
these articles are the ones your compliance lead will ask about — and where this repository helps:

| Obligation | Article (Reg. EU 2024/1689) | What LLMTeam already provides | What you must add |
| --- | --- | --- | --- |
| Transparency to users | Art. 50 | Every report is AI-generated and carries sources | A visible disclosure in your UI |
| Records / logging | Art. 12 (for high-risk) | Structured JSON logs, `RunRecord`, `run.json` per run | Retention and tamper-evidence |
| Human oversight | Art. 14 | Editor agent, guardrails, `human_approval` flag | A named approver and an approval record |
| Risk management | Art. 9 | Guardrails, evaluation harness, regression gate | A documented risk register |
| Technical documentation | Annex IV | Architecture and configuration docs in `documentation/` | Product-specific sections |
| Data governance | Art. 10 | PII redaction, local corpus, citable sources | Provenance policy for your corpus |

The dates and article numbers reflect the Regulation as adopted in 2024; guidance is still evolving,
so verify against the current consolidated text before relying on any mapping in a contract.

---

## 6. Dependency and licence hygiene

- Project licence: **MIT** (`LICENSE`).
- Runtime dependencies: CrewAI, pydantic, FastAPI, httpx, typer, rich, structlog, tenacity,
  python-dotenv, ddgs, PyYAML — all permissive (MIT/BSD/Apache-2.0).
- Optional: Playwright (Apache-2.0), Chromium (BSD-style).
- Generate a full report before shipping:

```bash
uv pip install pip-licenses
pip-licenses --format=markdown --with-urls > artifacts/licenses.md
```

CrewAI's tree includes transitive packages (LiteLLM and its provider SDKs). Review that list once
per release; it changes more often than your own code.

---

## 7. Incident response

1. **Contain** — rotate the model/search keys, disable the API key that was abused, stop the
   container.
2. **Assess** — the audit trail is `runs/` and the JSON logs. Every run has an id, a brief, guardrail
   notes and artefacts.
3. **Notify** — 72 hours under GDPR if personal data was affected.
4. **Fix** — prompt or guardrail change plus a regression case in `eval/harness.py`, so the same
   failure cannot ship twice.

---

## 8. Production checklist

- [ ] `LLMTEAM_API_KEYS` set; TLS terminated in front of the service.
- [ ] `LLMTEAM_ALLOW_CODE_EXECUTION=false`.
- [ ] `LLMTEAM_BROWSER_ALLOWED_DOMAINS` restricted to the sites you need.
- [ ] `LLMTEAM_TELEMETRY_ENABLED=false` unless you have a DPA covering it.
- [ ] Logs shipped off-host with a retention you can defend.
- [ ] `runs/` backed up (it is the deliverable and the audit trail).
- [ ] `llmteam eval` wired into CI.
- [ ] Secret scanner in CI.
- [ ] Container runs as non-root (the provided image uses uid 10001).
