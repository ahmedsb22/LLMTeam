# 06 — Orchestration and Flows

Two levels of orchestration, used for different questions:

- the **Crew** answers *how do five specialists produce one report*;
- the **Flow** answers *what happens around that report in production* — intake, quality gating,
  one revision round, publication.

---

## 1. The crew: a deterministic DAG

```mermaid
flowchart TD
    T1["1. Plan<br/>planner"] --> T2["2. Evidence log<br/>researcher"]
    T1 --> T3["3. Findings<br/>analyst"]
    T2 --> T3
    T1 --> T4["4. Report<br/>writer"]
    T2 --> T4
    T3 --> T4
    T4 --> T5["5. Review<br/>editor"]

    T4 -.->|guardrail| G{"citations ≥ 60%?<br/>≥ 2 sources?<br/>summary long enough?"}
    G -->|no| T4
    G -->|yes| T5
```

`Process.sequential` with explicit `context=[...]` between tasks. Each task sees exactly the
outputs it needs — no more, no less — which keeps token usage predictable and prevents the writer
from re-reading the whole evidence log.

### Why sequential and not hierarchical

| | Sequential (default) | Hierarchical |
| --- | --- | --- |
| Determinism | High | Low (manager decides steps) |
| Cost | Predictable | 1.5–3× higher |
| Debuggability | One task at a time | Manager reasoning must be inspected |
| Adapts to surprises | Through the planner task | Through the manager |
| Failure mode | One task fails | Manager loops |

Use hierarchical only when the task decomposition genuinely cannot be known up front. For research,
it can: the planner produces it, and you get to read it.

---

## 2. Tasks and schemas

| # | Task | Agent | Context | Schema |
| --- | --- | --- | --- | --- |
| 1 | Plan | planner | – | Markdown |
| 2 | Evidence log | researcher | 1 | Markdown |
| 3 | Findings | analyst | 1, 2 | Markdown |
| 4 | Report | writer | 1, 2, 3 | `ResearchReport` |
| 5 | Review | editor | 4 | `ReviewVerdict` |

Schemas are pydantic models in `src/llmteam/models.py`, passed as `output_pydantic`. The model is
constrained to the schema by CrewAI; the guardrail then validates semantic quality that no schema
can express (citations, coverage, leaked secrets).

---

## 3. Guardrails

A guardrail is a **function**, not a prompt. It receives the task output and returns
`(ok, payload_or_message)`; CrewAI retries the task up to `guardrail_max_retries` (default 2) when
`ok` is `False`.

```python
from llmteam.crew.tasks import make_report_guardrail

guardrail = make_report_guardrail(brief, require_citations=True, min_coverage=0.6)
ok, payload = guardrail(task_output)
```

What the report guardrail checks:

1. The output parses into `ResearchReport` (JSON fallback included).
2. At least two citations.
3. Citation coverage ≥ `LLMTEAM_MIN_CITATION_COVERAGE`.
4. Executive summary is long enough to be actionable.
5. No credential patterns leaked into the report.

```mermaid
sequenceDiagram
    participant W as Writer task
    participant G as Guardrail
    participant E as Editor task
    W->>G: ResearchReport
    G->>G: validate schema + coverage + secrets
    alt ok
        G-->>E: accepted payload
    else rejected
        G-->>W: reason string
        W->>G: revised report (max 2 retries)
        G-->>E: accepted, or task fails
    end
```

A guardrail that fails after retries fails the run — with the reason in
`RunRecord.guardrail_notes`. Silent degradation is not an option.

---

## 4. The Flow: production wrapper

```mermaid
flowchart LR
    S(["start"]) --> I["intake<br/>validate topic"]
    I --> R["research<br/>run crew"]
    R --> Q{"quality gate<br/>status == succeeded?"}
    Q -->|yes| P["publish<br/>write final.md"]
    Q -->|no, attempts < 2| V["revision_round<br/>re-run with issues in the brief"]
    V --> Q2{"after_revision"}
    Q2 --> P
    P --> E(["end"])
```

Implementation: `src/llmteam/crew/flow.py`, built with CrewAI's `Flow`, `@start`, `@listen`,
`@router` and a pydantic state model.

```python
from llmteam.crew.flow import run_pipeline

state = run_pipeline(
    "State of agent observability",
    audience="platform engineers",
    language="en",
    depth="standard",
)
print(state.status, state.final_path, state.attempts)
```

State fields: `topic`, `audience`, `language`, `depth`, `run_id`, `status`, `attempts`,
`max_attempts`, `issues`, `report_markdown`, `final_path`.

Notes from the implementation:

- Handler names must differ from router labels. CrewAI rejects a listener whose label equals its own
  method name (infinite-loop guard), which is why the handlers are `revision_round` and
  `publish_report` while the labels are `revise` and `publish`.
- The revision is **bounded** (`max_attempts = 2`). An unbounded review loop is the most expensive
  bug in multi-agent systems.
- The Flow is serialisable: state is a pydantic model, so it can be persisted between steps in a
  larger deployment.

---

## 5. Human in the loop

Set `LLMTEAM_HUMAN_APPROVAL=true` and attach `human_input=True` to the publication task when you
need a named approver:

```python
Task(..., human_input=True)   # blocks until the operator answers in the terminal
```

Use it for regulated deliverables. For a service, model approval as a separate API call
(`POST /v1/runs/{id}/approve` in your own wrapper) rather than blocking a worker thread.

---

## 6. Retries, failures and cost control

| Level | Mechanism | Configured by |
| --- | --- | --- |
| Provider | LiteLLM retries | `LLMTEAM_LLM_MAX_RETRIES` |
| Agent | ReAct iteration cap | `LLMTEAM_MAX_ITERATIONS` |
| Task | Guardrail retries | `guardrail_max_retries=2` in `tasks.py` |
| Flow | One revision round | `max_attempts` in the Flow state |
| Tool | Per-call timeout, `ToolResult.ok=False` | `browser_timeout_s`, `search_timeout_s` |
| API | Sliding-window rate limit | `LLMTEAM_RATE_LIMIT_PER_MINUTE` |
| Provider quota | Requests per minute | `LLMTEAM_MAX_RPM` |

Cost arithmetic for a standard run: 5 tasks × (1 planner + ~6 tool calls + 1 writer + 1 review) at
`gpt-4o-mini` prices lands around **$0.01–0.04**. A `gpt-4o` deep run can reach **$0.30**. The
record's `estimated_cost_usd` uses the table in `crew/research_crew.py`; treat it as an order of
magnitude, not an invoice.

---

## 7. Changing the pipeline

**Add a verification task** (e.g. "fact-check 3 findings against sources"):

1. Add the agent to `ROLES` and `TOOLSETS`.
2. Add a `Task` with `context=[write_task]` and `output_pydantic=FactCheck`.
3. Insert it before the review task, and update the review task's context.
4. Add a test asserting the task list length and order — `tests/test_crew.py` already checks that
   the writer task carries the right schema.

**Switch to a different provider mid-run**: not supported on purpose. Fail fast, retry the run.

**Parallelise research**: `async_execution=True` on the research task plus a join task works, but
token cost rises and ordering becomes non-deterministic. Measure before adopting.
