# 07 — API reference

FastAPI service exposing the platform over HTTP. Interactive schema: `/docs` (Swagger UI) and
`/openapi.json` once the server is running.

```bash
uv run llmteam serve --host 127.0.0.1 --port 8000
```

---

## 1. Endpoints

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/healthz` | – | Liveness (process is up) |
| GET | `/readyz` | – | Readiness (directories writable, credentials present, auth state) |
| GET | `/metrics` | – | Prometheus text exposition |
| GET | `/v1/tools` | ✅ | Tool catalogue with argument names |
| POST | `/v1/runs` | ✅ | Queue a run (or run synchronously with `wait: true`) |
| GET | `/v1/runs` | ✅ | List recent runs |
| GET | `/v1/runs/{run_id}` | ✅ | Full run record |
| GET | `/docs` | – | Swagger UI |

✅ = requires `Authorization: Bearer <token>` when `LLMTEAM_API_KEYS` is set; otherwise open (local
development only — `/readyz` reports `auth_enabled: false`).

---

## 2. Authentication

```http
Authorization: Bearer <one of LLMTEAM_API_KEYS>
```

- Missing or wrong token → `401` with `WWW-Authenticate: Bearer`.
- Rate limit exceeded → `429` with a human-readable message.
- The window is 60 s, per token (or per IP when auth is disabled).

---

## 3. POST /v1/runs

Request body:

| Field | Type | Default | Notes |
| --- | --- | --- | --- |
| `topic` | string | – | Required, 3–500 characters |
| `audience` | string | `technical decision makers` | Shapes tone and depth |
| `language` | string | `en` | Output language code |
| `depth` | `fast` \| `standard` \| `deep` | `standard` | Effort hint |
| `max_sources` | int | `6` | 1–20 |
| `must_include` | string[] | `[]` | Topics the editor checks |
| `urls` | string[] | `[]` | Seed URLs (must be `http(s)`) |
| `wait` | bool | `false` | Block until completion (demo/testing) |
| `dry_run` | bool | `false` | Build the crew, skip the provider |

```bash
curl -s -X POST http://localhost:8000/v1/runs \
  -H "Authorization: Bearer $LLMTEAM_KEY" \
  -H "Content-Type: application/json" \
  -d '{
        "topic": "EU AI Act obligations for LLM vendors",
        "audience": "compliance leads",
        "depth": "standard",
        "max_sources": 6
      }'
```

Response `202 Accepted`:

```json
{
  "run_id": "eu-ai-act-obligations-for-llm-vendors-9f2c1a0e-1765118400",
  "status": "queued",
  "report": null,
  "error": null,
  "guardrail_notes": ["queued as eu-ai-act-obligations-for-llm-vendors-9f2c1a0e-1765118400"],
  "metrics": {"started_at": "2026-12-07T17:40:00Z", "duration_ms": 0},
  "artifacts": {}
}
```

`wait: true` returns the finished record in the same response (still `202`, by design — the route
represents "accepted work", and the body tells you where it got to).

---

## 4. GET /v1/runs/{run_id}

```bash
curl -s http://localhost:8000/v1/runs/$RUN_ID -H "Authorization: Bearer $LLMTEAM_KEY"
```

```json
{
  "run_id": "eu-ai-act-obligations-for-llm-vendors-9f2c1a0e-1765118400",
  "status": "succeeded",
  "report": {
    "title": "What the EU AI Act requires from LLM vendors",
    "executive_summary": "General-purpose providers must publish a training-data summary …",
    "key_findings": [
      {
        "claim": "Article 53 requires a public summary of training data",
        "evidence": "The Act lists a detailed training-content summary among provider duties.",
        "confidence": 0.85,
        "citation_urls": ["https://eur-lex.europa.eu/…"]
      }
    ],
    "risks": ["Implementing guidance is still being drafted"],
    "next_steps": ["Map obligations to product surfaces"],
    "citations": [{"title": "Regulation (EU) 2024/1689", "url": "https://eur-lex.europa.eu/…"}],
    "markdown": "# What the EU AI Act requires …"
  },
  "error": null,
  "guardrail_notes": ["editor quality score: 8.4/10", "citation coverage 100%"],
  "metrics": {
    "started_at": "2026-12-07T17:40:00Z",
    "finished_at": "2026-12-07T17:41:52Z",
    "duration_ms": 112000,
    "input_tokens": 18450,
    "output_tokens": 3120,
    "estimated_cost_usd": 0.0046
  },
  "artifacts": {
    "report_markdown": "runs/<run_id>/report.md",
    "run_json": "runs/<run_id>/run.json"
  }
}
```

`404` if the id is unknown.

---

## 5. GET /v1/runs

```bash
curl -s "http://localhost:8000/v1/runs?limit=10&status=succeeded" -H "Authorization: Bearer $LLMTEAM_KEY"
```

```json
[
  {
    "run_id": "…-1765118400",
    "status": "succeeded",
    "topic": "EU AI Act obligations for LLM vendors",
    "started_at": "2026-12-07T17:40:00Z",
    "duration_ms": 112000
  }
]
```

Filters: `limit` (1–100), `status` (`queued`, `running`, `succeeded`, `failed`, `rejected`).

---

## 6. GET /v1/tools

```json
[
  {"name": "web_search", "description": "Search the public web …", "args": ["query", "max_results"]},
  {"name": "browse_page", "description": "Open a URL in a headless Chromium …", "args": ["url", "selector", "screenshot"]}
]
```

Useful for building a UI that shows what the agents can do, and for verifying that a deployment
actually has the browser extras installed.

---

## 7. Operational endpoints

```bash
curl -s localhost:8000/healthz
# {"status":"ok","version":"1.0.0"}

curl -s localhost:8000/readyz
# {"status":"ok","checks":{"model_credentials":true,"runs_dir_writable":true,
#  "workspace_writable":true,"auth_enabled":true}}

curl -s localhost:8000/metrics | head
# # HELP llmteam_runs_total llmteam runs total
# # TYPE llmteam_runs_total counter
# llmteam_runs_total{status="succeeded"} 12
```

`/readyz` returns `"degraded"` when a directory is not writable — the pod should not receive
traffic in that state.

---

## 8. Status codes

| Code | Meaning |
| --- | --- |
| `200` | Success (GET) |
| `202` | Run accepted (POST) |
| `401` | Missing/invalid bearer token |
| `404` | Unknown run id |
| `422` | Body failed validation (pydantic error detail) |
| `429` | Rate limit exceeded |
| `500` | Unexpected server error (a *failed run* is not a 500 — it is a 200/202 with `status: failed`) |

---

## 9. Polling client

```python
import time

import httpx

BASE = "http://localhost:8000"
HEADERS = {"Authorization": "Bearer change-me"}

with httpx.Client(base_url=BASE, headers=HEADERS, timeout=30) as client:
    created = client.post(
        "/v1/runs",
        json={"topic": "Cost drivers of RAG at scale", "audience": "engineering managers"},
    ).json()
    run_id = created["run_id"]

    for _ in range(120):
        record = client.get(f"/v1/runs/{run_id}").json()
        if record["status"] in {"succeeded", "failed", "rejected"}:
            break
        time.sleep(2)

    print(record["status"])
    if record["report"]:
        print(record["report"]["markdown"][:800])
```

Exponential backoff is kinder below 10 s intervals; the run takes tens of seconds to a few minutes.

---

## 10. Deployment notes

- Run behind a TLS terminator (nginx, Caddy, a cloud load balancer). The app speaks plain HTTP.
- `RunManager` is process-local. Scale horizontally only after moving the queue to a broker
  (Celery/RQ/Arq) — see [11 Commercialisation](11-commercialization.md#4-scaling-topology).
- Each worker holds at most `max_workers` concurrent crews (default 2). Set container memory to
  ~1 GB per worker with the browser enabled.
- Persist `runs/` and `artifacts/` as volumes; they are the audit trail.
