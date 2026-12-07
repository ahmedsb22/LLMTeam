# Diagrams

Every Mermaid diagram in this documentation, collected in one place so they can be reviewed,
exported or pasted into a deck.

**Rendering notes**

- All diagrams use Mermaid 10+ syntax and render natively on GitHub, GitLab, VS Code (Markdown
  Preview Mermaid Support) and most wikis.
- Node labels containing spaces, punctuation or non-ASCII characters are quoted (`["like this"]`).
  Mermaid treats unquoted `(`, `)`, `{`, `}` and `-` as syntax.
- Router labels in `flowchart` (`|label|`) avoid `:` because the colon starts a shape definition.
- `stateDiagram-v2` is used instead of `stateDiagram` for portability.
- To render locally without a browser: `npx -y @mermaid-js/mermaid-cli -i diagrams.md -o diagrams.pdf`.

---

## 1. System context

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
    LLM -->|OpenAI-compatible| Provider["OpenAI, OpenRouter, Groq, vLLM, Ollama"]
```

---

## 2. Layers and dependencies

```mermaid
flowchart TB
    subgraph Interfaces["Interfaces"]
        CLI2["cli.py — Typer"]
        API2["api/app.py — FastAPI"]
    end

    subgraph Orchestration["Orchestration"]
        RC["crew/research_crew.py"]
        FL["crew/flow.py"]
        RM["runner.py"]
    end

    subgraph Cognition["Agents and tasks"]
        AG["crew/agents.py"]
        TK["crew/tasks.py"]
    end

    subgraph Capability["Capabilities"]
        REG["tools/registry.py"]
        SR["tools/search.py"]
        BR["tools/browser.py"]
        HT["tools/http.py"]
        FI["tools/files.py"]
        PY["tools/python_exec.py"]
        RT["retrieval.py"]
    end

    subgraph Trust["Trust and state"]
        GR["guardrails.py"]
        SB["sandbox.py"]
        ST["memory.py"]
        MD["models.py"]
        OB["observability.py"]
    end

    Interfaces --> Orchestration
    Orchestration --> Cognition
    Cognition --> Capability
    Cognition --> Trust
    Orchestration --> Trust
```

---

## 3. Crew task graph with guardrail loop

```mermaid
flowchart TD
    T1["1. Plan<br/>planner"] --> T2["2. Evidence log<br/>researcher"]
    T1 --> T3["3. Findings<br/>analyst"]
    T2 --> T3
    T1 --> T4["4. Report<br/>writer"]
    T2 --> T4
    T3 --> T4
    T4 -.->|guardrail| G{"citations >= 60 percent<br/>and >= 2 sources"}
    G -->|no| T4
    G -->|yes| T5["5. Review<br/>editor"]
```

---

## 4. Request lifecycle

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
    participant S as SQLite and files

    C->>A: POST /v1/runs
    A->>A: auth and rate limit
    A->>M: submit brief
    M->>S: save queued record
    M-->>A: 202 with run_id
    A-->>C: 202

    M->>O: execute in worker thread
    O->>G: screen_input
    alt rejected
        G-->>O: violations
        O->>S: status rejected
    else accepted
        O->>K: build and kickoff
        loop each task
            K->>T: tool call
            T-->>K: ToolResult JSON
        end
        K-->>O: CrewOutput
        O->>G: validate_report
        O->>S: status and report.md
    end

    C->>A: GET /v1/runs/{id}
    A->>S: load record
    A-->>C: 200 with report and metrics
```

---

## 5. Agent collaboration

```mermaid
sequenceDiagram
    participant P as Planner
    participant R as Researcher
    participant An as Analyst
    participant W as Writer
    participant E as Editor
    participant Web as Web and tools

    P->>P: decompose the brief
    P->>R: sub-questions and queries
    R->>Web: web_search, fetch_page, browse_page
    Web-->>R: snippets and page text
    R->>An: evidence log with URLs
    An->>Web: verify ambiguous claims
    An->>W: findings with confidence
    W->>E: structured ResearchReport
    E->>E: check claims against sources
    E-->>W: issues and corrected markdown
    E->>E: verdict approved or rejected
```

---

## 6. Run state machine

```mermaid
stateDiagram-v2
    [*] --> Queued
    Queued --> Running: worker picks it up
    Running --> Rejected: input guardrail fails
    Running --> Failed: provider error or output guardrail fails
    Running --> Succeeded: report validated
    Failed --> [*]
    Rejected --> [*]
    Succeeded --> [*]
```

---

## 7. Flow pipeline

```mermaid
flowchart LR
    S(["start"]) --> I["intake<br/>validate topic"]
    I --> R["research<br/>run crew"]
    R --> Q{"quality gate<br/>succeeded?"}
    Q -->|yes| P["publish_report<br/>write final.md"]
    Q -->|"no, attempts below max"| V["revision_round<br/>re-run with issues"]
    V --> Q2{"after_revision"}
    Q2 --> P
    P --> E(["end"])
```

---

## 8. Data model

```mermaid
erDiagram
    RUN ||--|| BRIEF : "has one"
    RUN ||--o| REPORT : "produces"
    RUN ||--|| METRICS : "records"
    REPORT ||--o{ FINDING : "contains"
    REPORT ||--o{ CITATION : "cites"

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
    }
    METRICS {
        int duration_ms
        int input_tokens
        int output_tokens
        float estimated_cost_usd
    }
```

---

## 9. Browser safety path

```mermaid
flowchart TD
    U["URL from model or brief"] --> P["Parse scheme and host"]
    P -->|not http or https| X["Reject"]
    P --> H{"Host in allowlist?"}
    H -->|"allowlist set, host absent"| X
    H --> D["DNS resolve"]
    D --> I{"Private, loopback,<br/>link-local, reserved?"}
    I -->|yes| X
    I -->|no| L["Launch Chromium"]
    L --> N["Navigate with timeout"]
    N --> T["Extract text, cap chars"]
    T --> RR["ToolResult with citation"]
```

---

## 10. CI pipeline

```mermaid
flowchart LR
    PR["Pull request"] --> L["Ruff"]
    PR --> M["mypy"]
    PR --> T["pytest on 3.11, 3.12, 3.13"]
    PR --> B["uv build and wheel smoke test"]
    PR --> D["docker build"]
    L --> G{"all green?"}
    M --> G
    T --> G
    B --> G
    D --> G
    G -->|yes| R["Review and merge"]
    G -->|no| F["Fix"]
```

---

## 11. Scaled deployment

```mermaid
flowchart TB
    LB["TLS terminator"] --> API1["api-1"]
    LB --> API2["api-2"]

    API1 --> Q[("Durable queue")]
    API2 --> Q
    Q --> W1["worker-1"]
    Q --> W2["worker-2"]
    Q --> W3["worker-n"]

    W1 --> PG[("Postgres")]
    W2 --> PG
    W3 --> PG
    W1 --> OBJ[("Object storage")]
    W1 --> PROM["Prometheus"]
    API1 --> PROM

    W1 --> LLM["Model provider"]
    W3 --> LLM
```

---

## 12. Documentation map

```mermaid
flowchart TD
    subgraph Foundation["Foundation"]
        A1["01 Architecture"]
        B1["02 Installation"]
        C1["03 Configuration"]
    end

    subgraph Build["Building blocks"]
        D1["04 Agents and tools"]
        E1["05 Browser automation"]
        F1["06 Orchestration and Flows"]
    end

    subgraph Operate["Operating"]
        G1["07 API reference"]
        H1["08 CLI reference"]
        I1["09 Evaluation and observability"]
        J1["10 Security and compliance"]
    end

    subgraph Deliver["Delivering"]
        K1["11 Commercialisation"]
        L1["12 Troubleshooting"]
        M1["13 Contributing and releasing"]
        N1["14 Guide en francais"]
    end

    A1 --> D1
    A1 --> F1
    B1 --> C1
    C1 --> G1
    D1 --> E1
    F1 --> G1
    G1 --> I1
    H1 --> I1
    I1 --> J1
    J1 --> K1
    L1 --> B1
    M1 --> K1

    classDef doc fill:#eef6ff,stroke:#3b82f6,color:#0b2545
    class A1,B1,C1,D1,E1,F1,G1,H1,I1,J1,K1,L1,M1,N1 doc
```
