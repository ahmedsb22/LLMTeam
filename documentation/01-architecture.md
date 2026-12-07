# 01 — Architecture

LLMTeam is a multi-agent system with a deliberately boring shell: a typed Python package, a CLI, an
HTTP API and a container. The interesting part is the contract between the probabilistic core (the
LLM) and the deterministic shell (guardrails, tools, schemas, evaluation).

---

## 1. Design principles

1. **The model proposes, code disposes.** Every model output that matters crosses a pydantic schema
   or a guardrail function. Nothing is trusted because it "looks right".
2. **Least privilege per agent.** An agent only gets the tools its mandate needs. The writer cannot
   browse; the researcher cannot write files.
3. **Deterministic edges.** Input screening, output validation, scoring and persistence are pure
   functions with tests. They cannot hallucinate.
4. **Everything is a record.** A run is a `RunRecord` with metrics, guardrail notes, artefacts and
   a status. If it is not in the record, it did not happen.
5. **Local by default.** Storage, browsers and caches live inside the repository or a configured
   directory. Nothing is written to the user's home directory.
6. **Optional heavy dependencies.** Playwright is an extra, code execution is off by default, and
   the search provider can be swapped without touching the crew.

---

## 2. System context

```mermaid
flowchart TB
    User["Operator / integrator"] -->|CLI| CLI["llmteam CLI"]
    User -->|HTTPS| API["FastAPI service"]

    CLI --> Core["Orchestration core"]
    API --> Runner["RunManager thread pool"]
    Runner --> Core

    Core --> Crew["CrewAI crew"]
    Core --> Flow["CrewAI Flow"]
    Core --> Store[("SQLite: runs, notes")]
    Core --> FS[("runs/ artifacts/ workspace/")]

    Crew --> Tools["Tool layer"]
    Tools --> Web["Public web"]
    Tools --> Browser["Headless Chromium"]
    Tools --> KB[("knowledge/ corpus")]

    Crew --> LLM["LLM provider"]
    LLM -->|OpenAI-compatible| Provider["OpenAI, OpenRouter, Groq, vLLM, Ollama…"]

    Core --> Logs["Structured logs"]
    API --> Metrics["Prometheus /metrics"]
```

The provider is reached through LiteLLM (CrewAI's wrapper), so switching from OpenAI to a
self-hosted vLLM endpoint is an environment variable, not a code change.

---

## 3. Layers

```mermaid
flowchart TB
    subgraph Interfaces["Interfaces"]
        CLI["cli.py — Typer"]
        API["api/app.py — FastAPI"]
        EX["examples/"]
    end

    subgraph Orchestration["Orchestration"]
        RC["crew/research_crew.py — build, run, extract"]
        FL["crew/flow.py — intake, gate, revise, publish"]
        RM["runner.py — queue and poll"]
    end

    subgraph Cognition["Agents and tasks"]
        AG["crew/agents.py — 5 roles, toolsets"]
        TK["crew/tasks.py — 5 tasks, schemas, guardrail"]
        PR["prompts embedded in task descriptions"]
    end

    subgraph Capability["Capabilities"]
        REG["tools/registry.py — CrewAI adapters"]
        SR["tools/search.py"]
        BR["tools/browser.py — Playwright"]
        HT["tools/http.py — hardened fetch"]
        FL2["tools/files.py — sandboxed IO"]
        PY["tools/python_exec.py — isolated"]
        RT["retrieval.py — BM25 RAG"]
    end

    subgraph Trust["Trust and state"]
        GR["guardrails.py"]
        SB["sandbox.py"]
        ST["memory.py — Store"]
        MD["models.py — schemas"]
        OB["observability.py"]
    end

    Interfaces --> Orchestration
    Orchestration --> Cognition
    Cognition --> Capability
    Cognition --> Trust
    Orchestration --> Trust
```

Each layer only imports downward. `guardrails.py` has no idea that CrewAI exists, which is why it
can be tested in milliseconds.

---

## 4. The crew at a glance

| Agent | Role | Tools | Output |
| --- | --- | --- | --- |
| `planner` | Research Strategist | `search_knowledge`, `recall` | Sub-questions, queries, falsification criteria |
| `researcher` | Web Researcher | `web_search`, `fetch_page`, `browse_page` | Evidence log with URLs |
| `analyst` | Evidence Analyst | `browse_page`, `run_browser_plan`, `run_python`, `search_knowledge` | Findings with confidence and citations |
| `writer` | Report Writer | `write_file`, `read_file` | `ResearchReport` (structured) |
| `editor` | Quality & Compliance Editor | `search_knowledge`, `write_file` | `ReviewVerdict` + corrected Markdown |

The process is **sequential**, not hierarchical. Sequential execution is reproducible, cheaper, and
far easier to debug; the planner produces the decomposition that a hierarchical manager would have
improvised, but it does so once, in a task with an explicit schema.

---

## 5. Request lifecycle

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant A as FastAPI
    participant M as RunManager
    participant O as run_research
    participant G as Guardrails
    participant K as Crew
    participant T as Tools
    participant S as SQLite + files

    C->>A: POST /v1/runs {topic, wait:false}
    A->>A: auth + rate limit
    A->>M: submit(brief)
    M->>S: save queued record
    M-->>A: 202 {run_id, status:queued}
    A-->>C: 202

    M->>O: execute in worker thread
    O->>G: screen_input(topic)
    alt rejected
        G-->>O: violations
        O->>S: status=rejected
    else accepted
        O->>K: build + kickoff
        loop each task
            K->>T: tool call
            T-->>K: ToolResult JSON
        end
        K-->>O: CrewOutput
        O->>G: validate_report
        O->>S: status=succeeded/failed + report.md
    end

    C->>A: GET /v1/runs/{id}
    A->>S: load record
    A-->>C: 200 {status, report, metrics}
```

A run that fails is still a successful API interaction: the record carries `status: failed` and the
error. The HTTP layer never leaks a provider stack trace to the caller.

---

## 6. Run lifecycle

```mermaid
stateDiagram-v2
    [*] --> Queued
    Queued --> Running: worker picks it up
    Running --> Rejected: input guardrail fails
    Running --> Failed: provider error, missing report, output guardrail fails
    Running --> Succeeded: report validated
    Failed --> [*]
    Rejected --> [*]
    Succeeded --> [*]

    note right of Failed
        The record keeps the error,
        the artefacts written so far
        and the guardrail notes.
    end note
```

`dry_run` short-circuits after crew construction and returns `queued` with the note
`dry-run: provider not called` — useful in CI and for smoke tests.

---

## 7. Data model

```mermaid
erDiagram
    RUN ||--|| BRIEF : "has one"
    RUN ||--o| REPORT : "produces"
    RUN ||--|| METRICS : "records"
    REPORT ||--o{ FINDING : "contains"
    REPORT ||--o{ CITATION : "cites"
    RUN ||--o{ NOTE : "writes to memory"

    RUN {
        string run_id PK
        string status
        string error
        string created_at
    }
    BRIEF {
        string topic
        string audience
        string language
        string depth
        int max_sources
    }
    REPORT {
        string title
        string executive_summary
        string markdown
    }
    FINDING {
        string claim
        float confidence
        string evidence
    }
    CITATION {
        string title
        string url
        string snippet
        datetime retrieved_at
    }
    METRICS {
        int duration_ms
        int input_tokens
        int output_tokens
        float estimated_cost_usd
    }
    NOTE {
        string namespace
        string content
    }
```

SQLite holds two tables, `runs` (JSON payload plus indexed columns) and `notes` (namespaced
long-term memory). The JSON payload is the pydantic model, so the schema can evolve without a
migration for additive fields. Swap `memory.Store` for a Postgres implementation when you need
multi-node concurrency — the interface is four methods.

---

## 8. Files produced by a run

```
runs/
├── llmteam.sqlite3              # run records + notes
└── <run_id>/
    ├── run.json                 # full RunRecord (status, metrics, guardrail notes)
    ├── report.md                # the report
    └── final.md                 # Flow only: post-review version
artifacts/
└── <hash>-screenshot.png        # browser screenshots
workspace/                       # file tools are sandboxed here
```

---

## 9. Extension points

| Need | Where | Notes |
| --- | --- | --- |
| New tool | `tools/` + `tools/registry.py` | Pure function first, adapter second |
| New agent | `crew/agents.py` (`ROLES`, `TOOLSETS`) | Keep the mandate narrow |
| New task or schema | `crew/tasks.py` + `models.py` | Add a guardrail if correctness matters |
| Different process | `crew/research_crew.py` | `Process.hierarchical` needs a manager LLM |
| Vector retrieval | `retrieval.py` | Implement the same `search()` signature |
| Another store | `memory.py` | Four methods: save, get, list, notes |
| Another provider | `config.py` | `LLMTEAM_LLM_MODEL` + optional base URL |

---

## 10. What is deliberately *not* here

Honest scope is part of architecture:

- **No desktop GUI automation** (PyAutoGUI, PyWinAuto). It needs an unlocked interactive desktop,
  cannot run in containers or CI, and is untestable server-side. See
  [05 Browser automation](05-browser-automation.md#why-not-pyautogui-or-pywinauto) for the full
  reasoning and the case where you would add it.
- **No agent-to-agent free chat.** Delegation is disabled; the pipeline is a DAG of tasks with
  explicit context. Free-form chatter multiplies cost and destroys reproducibility.
- **No vector database.** BM25 over a local corpus is enough for a few thousand chunks and has no
  operational surface.
- **No in-process scheduler.** The queue is a thread pool; for cron-style recurring briefs use
  `cron`/Kubernetes CronJob and call the CLI or the API.
