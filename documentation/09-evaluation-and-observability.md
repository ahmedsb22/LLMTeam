# 09 — Evaluation and observability

You cannot improve a multi-agent system you cannot measure. This page covers the deterministic
rubric, the golden set, the metrics the service exposes and how to wire it all into CI and a
dashboard.

---

## 1. Why a deterministic rubric

LLM-as-a-judge is useful for open-ended quality, but it is expensive, non-reproducible and easy to
game. The rubric here encodes what a reviewer checks by hand, in code, so it can gate a merge:

| Dimension | Weight | Measures | Fails when |
| --- | --- | --- | --- |
| Grounding | 40% | Citation coverage; citation URLs present in the source list | Findings without sources, dangling URLs |
| Structure | 25% | Title, summary length, ≥3 findings, risks, next steps | Missing sections |
| Specificity | 20% | Numbers and dates, minus hedging phrases | "might", "possibly", vague prose |
| Concision | 15% | 200–1200 words sweet spot | A 4000-word "executive" brief |

Total is 0–10. Default passing threshold: **6.5** for evaluation, **0.6 coverage** for the runtime
guardrail (they are different gates: one is research quality, the other is truthfulness).

```python
from llmteam.eval.rubric import score_report

score = score_report(report)
print(score.as_dict())
# {'grounding': 10.0, 'structure': 10.0, 'specificity': 8.8, 'concision': 10.0, 'total': 9.76, 'notes': []}
```

---

## 2. Modes

```bash
uv run llmteam eval                    # offline: score reports already in runs/*/report.md
uv run llmteam eval --live --limit 1   # live: generate with the crew, then score
```

Offline mode is what CI runs: no key, no network, no cost. Live mode is what you run before a
release candidate, on one or two cases, to confirm the prompts still produce a good report.

---

## 3. Golden set

`src/llmteam/eval/harness.py` holds three versioned cases:

| id | Topic | Audience |
| --- | --- | --- |
| `ai-act-vendors` | EU AI Act obligations for LLM vendors | compliance leads |
| `agent-observability` | Observability patterns for LLM agents in production | platform engineers |
| `rag-cost` | Cost drivers of RAG at scale | engineering managers |

Keep the set small and stable. It is a **regression gate**, not a benchmark: adding cases is cheap,
but changing them invalidates your history. When you add a case, record the baseline score in the
pull request.

---

## 4. Metrics

Exposed at `GET /metrics` in Prometheus text format, rendered from the in-process registry
(`llmteam/observability.py`):

| Metric | Type | Labels | Meaning |
| --- | --- | --- | --- |
| `llmteam_runs_total` | counter | `status` | Completed runs by outcome |
| `llmteam_run_duration_ms_sum` / `_count` | counter | – | Run duration distribution |
| `llmteam_tool_calls_total` | counter | `tool`, `ok` | Tool usage |
| `llmteam_tool_failures_total` | counter | `tool` | Tool failures |
| `llmteam_span_total` | counter | `span`, `status` | Internal spans (e.g. `crew.kickoff`) |
| `llmteam_span_duration_ms_sum` / `_count` | counter | `span` | Span latency |

A minimal Grafana panel set:

- Success rate: `sum(rate(llmteam_runs_total{status="succeeded"}[15m])) / sum(rate(llmteam_runs_total[15m]))`
- p50/p95 duration from `llmteam_run_duration_ms_sum / llmteam_run_duration_ms_count`
- Tool failure ratio per tool
- Runs per hour, by status

---

## 5. Logs

Structured, one JSON object per line, with a `run_id` bound to the context for every line produced
during a run:

```json
{"event":"span","span":"crew.kickoff","status":"ok","duration_ms":41230.5,
 "topic":"EU AI Act obligations","model":"openai/gpt-4o-mini","run_id":"…-1765118400",
 "level":"info","timestamp":"2026-12-07T17:41:52.114Z"}
```

| Event | When | Fields worth alerting on |
| --- | --- | --- |
| `run.rejected` | Input guardrail failed | `reasons` |
| `run.failed` | Provider or output failure | `error` |
| `guardrail.passed` | Report accepted | `coverage` |
| `tool.skipped` | Optional dependency missing | `tool`, `reason` |
| `span` | Any timed block | `duration_ms`, `status` |
| `flow.*` | Flow steps | `attempt`, `path` |

Secrets never appear in logs: `Settings.redacted()` masks them and tools never log payloads.

---

## 6. Tracing

Telemetry is opt-in (`LLMTEAM_TELEMETRY_ENABLED=true`), which flips
`CREWAI_TRACING_ENABLED`/`OTEL_SDK_DISABLED` in `env.py`. With it on, CrewAI's own listener exports
spans; with it off (the default) nothing leaves the process. For Langfuse or an OTel collector, add
the exporter in your deployment layer — the application code does not need to change.

```mermaid
flowchart LR
    CREW["Crew + tools"] --> EV["structlog events"]
    CREW --> MET["Metrics registry"]
    EV --> OUT1["stdout JSON"] --> LOKI["Loki / CloudWatch / Datadog"]
    MET --> OUT2["GET /metrics"] --> PROM["Prometheus"] --> GRAF["Grafana"]
    CREW -.->|opt-in| OTEL["OTel / CrewAI tracing"]
```

---

## 7. CI gate

```yaml
- name: Quality gate
  run: |
    uv run pytest -q
    uv run llmteam eval --threshold 7 --save artifacts/eval.json
```

Because the offline mode scores saved reports, a repository without run artefacts will report
`cases: 0`. Two options:

1. Commit one representative report under `tests/fixtures/` and point the harness at it.
2. Run one live case in a scheduled (nightly) job with the provider key in secrets.

The CI workflow in this repository runs the tests and the lint/type gates on every push; the live
evaluation is left to the operator because it costs money.

---

## 8. What to measure next

If you extend the platform, these are the numbers that actually predict customer happiness:

| Metric | Why | How |
| --- | --- | --- |
| Citation click-through | Are the sources real and useful? | A UI counter, or sample 20 reports per week |
| Time to first useful sentence | Perceived latency | Duration of the writer task only |
| Revision rate | Editor rejecting the first draft | `attempts` in the Flow state |
| Cost per accepted report | Unit economics | `estimated_cost_usd` summed per month |
| Guardrail rejection reasons | Where prompts drift | `run.rejected` events |
