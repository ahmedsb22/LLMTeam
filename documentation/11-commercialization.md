# 11 — Commercialisation

What it takes to sell this, honestly: what is already product-grade, what is a deliberate gap, and
the numbers you need before quoting a price.

---

## 1. What is already product-grade

| Capability | State | Evidence |
| --- | --- | --- |
| Deterministic output contract | ✅ | pydantic schemas + guardrail with retries |
| Reproducible operations | ✅ | one settings object, structured logs, run records |
| Containers | ✅ | `Dockerfile`, `docker-compose.yml`, unprivileged user, healthcheck |
| API with auth and quotas | ✅ | bearer tokens, sliding-window rate limit, `/readyz` |
| Cost visibility | ✅ | token and cost estimate per run |
| Quality gate in CI | ✅ | offline rubric, golden set |
| Security posture documented | ✅ | `SECURITY.md`, threat model, SSRF/sandbox controls |
| Tests and typing | ✅ | 107 tests, Ruff, mypy strict-ish |
| Telemetry opt-in | ✅ | off by default |

## 2. What is deliberately missing (and what to charge for)

| Gap | Effort | Why it is a paid tier |
| --- | --- | --- |
| Multi-tenancy (per-tenant keys, quotas, storage) | 1–2 weeks | Every B2B contract asks for isolation |
| SSO (SAML/OIDC) and RBAC | 1 week | Procurement gate |
| Durable queue (Celery/RQ/Arq) + retries | 3–5 days | Required above one node |
| Scheduled briefs (cron + delivery to email/Slack) | 2–4 days | The feature users ask for second |
| Audit export and retention controls | 3 days | Compliance buyers |
| Billing / usage metering | 1 week | Only needed if you sell self-serve |
| White-label report templates | 2–3 days | Agency resellers |

None of these change the architecture; they are additive around the core.

---

## 3. Delivery models

| Model | Who buys it | What you ship | Pricing shape |
| --- | --- | --- | --- |
| **Self-hosted licence** | Enterprises, regulated sectors | Wheel + container + docs + support | Annual per-instance + support % |
| **Managed API** | SaaS builders, agencies | Hosted `/v1/runs` with your keys | Per run, or per 1k reports |
| **Vertical product** | Compliance, VC/PE diligence, analysts | Branded reports with your prompts and corpus | Per seat or per project |
| **Agency / white-label** | Consultancies | Private deployment + custom tools | Setup fee + monthly |

The codebase fits all four because the crew, tools and guardrails are separate: a vertical product
changes prompts, knowledge and report templates, not the platform.

### Unit economics worksheet

With `openai/gpt-4o-mini`, a standard run costs roughly **$0.01–0.04** in tokens and 60–120 s of one
worker. With `gpt-4o`, **$0.15–0.35**.

| Line item | Per report |
| --- | --- |
| Model tokens | $0.02–0.35 |
| Compute (1 CPU, 2 min) | $0.001–0.003 |
| Browser (if enabled) | ~+15% time |
| **Gross cost** | **≈ $0.03–0.40** |

At $5–25 per report, margins are healthy; the constraint is quality and turnaround, not compute.
Price on the decision the report supports, never on tokens.

---

## 4. Scaling topology

```mermaid
flowchart TB
    LB["TLS terminator / load balancer"] --> API1["api-1"]
    LB --> API2["api-2"]

    API1 --> Q[("Durable queue<br/>Redis / SQS")]
    API2 --> Q
    Q --> W1["worker-1<br/>crew + tools"]
    Q --> W2["worker-2<br/>crew + tools"]
    Q --> W3["worker-n"]

    W1 --> PG[("Postgres<br/>runs, notes")]
    W2 --> PG
    W3 --> PG
    W1 --> OBJ[("Object storage<br/>reports, screenshots")]
    W1 --> PROM["Prometheus"]
    API1 --> PROM

    W1 --> LLM["Model provider"]
    W3 --> LLM
```

Migration path from the shipped design:

1. **Now** — one process, thread pool, SQLite. Fine up to ~100 runs/hour.
2. **Add a broker** — replace `RunManager` internals with Celery/RQ; keep the same `submit`
   signature. `run_research` already takes a `run_id`, so retries are idempotent.
3. **Move storage** — implement `Store` against Postgres (four methods). Keep the JSON payload
   column so the schema evolves without migrations.
4. **Scale workers** — one Chromium per worker; budget 1 GB RAM each.

---

## 5. SLA shaping

| Promise | Realistic target | How to keep it |
| --- | --- | --- |
| API availability | 99.5% single region | Healthchecks, rolling deploys |
| Run acceptance latency | p95 < 300 ms | Queueing, not inline execution |
| Report turnaround | p95 < 3 min (`standard`) | `max_iterations`, `max_sources`, model choice |
| Report quality | rubric ≥ 7/10 mean | Golden set in CI, weekly sample review |
| Data residency | your region | Self-host, or an EU provider endpoint |

Never promise a report is *correct*; promise it is *cited*, *reproducible* and *reviewable*. The
editor agent and the coverage gate are what make that promise defensible.

---

## 6. Go-to-market notes

- **Lead with the artefact.** The demo is one command producing a cited report with run metrics.
- **Show the record.** `run.json` + `report.md` is the audit trail a regulated buyer wants.
- **Publish the security page.** `documentation/10-security-and-compliance.md` answers 80% of a
  vendor questionnaire.
- **Be explicit about limits.** CAPTCHAs, 2FA and paywalls are out of scope; saying so early builds
  trust and avoids support tickets.
- **Ship the French guide.** `documentation/14-guide-francais.md` exists because the first market
  for this project is francophone.

---

## 7. Roadmap (suggested order)

| Horizon | Item | Why now |
| --- | --- | --- |
| 1.1 | Durable queue adapter | First real traffic spike |
| 1.1 | Scheduled briefs + email/Slack delivery | Recurring usage is what retains |
| 1.2 | Multi-tenancy and quotas | First B2B contract |
| 1.2 | Vector retrieval option | Corpora above ~5k chunks |
| 1.3 | Approval UI + audit export | Regulated buyers |
| 1.4 | Tool marketplace (MCP) | Ecosystem play |

CrewAI supports MCP servers; adding a curated set of vetted tools is the natural extensibility
story once the core is stable.

---

## 8. Licence strategy

The project ships under MIT. That maximises adoption and is appropriate for a platform you sell as
*deployment + support + vertical solutions*, not as source access. If you later need a commercial
edge, the usual split is:

- **MIT** for the core platform (this repository),
- **Commercial** for SSO, multi-tenancy, managed hosting and the vertical prompt packs,
- **Support contract** for SLAs, security updates and onboarding.

Keep `LICENSE`, `CITATION.cff` and the changelog accurate as you go — buyers read them before they
read your code.
