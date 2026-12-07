# 04 — Agents and tools

The crew is five specialists and ten tools. This page documents both, and how to add your own
without breaking the contract that keeps the system reliable.

---

## 1. Why five agents and not one

A single agent with all ten tools and one long prompt fails in a characteristic way: it starts
searching, drifts into writing, forgets to cite, and cannot tell you which step went wrong. The
split buys three things:

1. **Auditable failure.** If the report is weak, you look at the evidence log. If the evidence log is
   empty, the researcher failed, not the writer.
2. **Least privilege.** The writer physically cannot invent a URL because it has no browsing tool.
3. **Cheaper retries.** A failed editor pass retries one task, not the whole run.

```mermaid
flowchart LR
    P["planner<br/>strategist"] --> R["researcher<br/>web evidence"]
    P --> A["analyst<br/>findings + confidence"]
    R --> A
    A --> W["writer<br/>structured report"]
    W --> E["editor<br/>verdict + fixes"]
    KB[("knowledge/")] -.-> P
    KB -.-> A
    KB -.-> E
    MEM[("notes")] -.-> P
```

---

## 2. Agent reference

### `planner` — Research Strategist

- **Goal:** turn the brief into 3–6 answerable sub-questions, precise queries, and falsification
  criteria.
- **Tools:** `search_knowledge`, `recall`.
- **Why no web search:** planning is a reasoning task. Letting the planner browse makes it start
  researching instead of planning, and the plan disappears into prose.

### `researcher` — Web Researcher

- **Goal:** collect primary evidence; never invent a source.
- **Tools:** `web_search`, `fetch_page`, `browse_page`.
- **Output contract:** one block per source, URL first, with the passage that answers the
  sub-question.

### `analyst` — Evidence Analyst

- **Goal:** deduplicate, reconcile contradictions, attach confidence and citations.
- **Tools:** `browse_page`, `run_browser_plan`, `run_python`, `search_knowledge`.
- **Why Python:** arithmetic and table reshaping are where LLMs are least reliable and code is most
  reliable. `run_python` is disabled by default.

### `writer` — Report Writer

- **Goal:** answer-first report in the requested language for the requested audience.
- **Tools:** `write_file`, `read_file`.
- **Schema:** `output_pydantic=ResearchReport`, plus a deterministic guardrail.

### `editor` — Quality & Compliance Editor

- **Goal:** block unsupported, uncited, off-brief or unsafe reports.
- **Tools:** `search_knowledge`, `write_file`.
- **Schema:** `output_pydantic=ReviewVerdict` (`approved`, `quality_score`, `issues`, `strengths`,
  `final_markdown`).

Adding an agent means editing `ROLES` and `TOOLSETS` in `src/llmteam/crew/agents.py` and adding a
task in `crew/tasks.py`. Keep the mandate to one sentence; if it needs two, it is two agents.

---

## 3. Tool reference

Every tool returns JSON: `{tool, ok, summary, data, citations, duration_ms, error}`. Agents parse
this reliably because the shape never changes.

| Tool | Arguments | Returns | Side effects |
| --- | --- | --- | --- |
| `web_search` | `query`, `max_results` | Ranked titles, URLs, snippets | Network |
| `fetch_page` | `url` | Page text (no JavaScript) | Network, SSRF-guarded |
| `browse_page` | `url`, `selector?`, `screenshot?` | Rendered text, citation, optional PNG | Launches Chromium |
| `run_browser_plan` | `steps[]` | Per-step log + extracted text | Launches Chromium |
| `search_knowledge` | `query`, `top_k` | Passages with source and score | None |
| `read_file` | `path` | File content | None |
| `write_file` | `path`, `content` | Bytes written | Writes under `workspace/` |
| `run_python` | `code` | stdout, stderr, exit code | Opt-in subprocess |
| `remember` | `content`, `namespace` | Note id | Writes to SQLite |
| `recall` | `namespace`, `limit` | Recent notes | None |

Tool selection rule used by the agents' prompts: **static page → `fetch_page`; JavaScript app,
login, pagination or interaction → `browse_page`/`run_browser_plan`; internal policy → `search_knowledge`.**

### `fetch_page` vs `browse_page`

| | `fetch_page` | `browse_page` |
| --- | --- | --- |
| Cost | ~0.2 s | ~1–3 s + browser memory |
| JavaScript | No | Yes |
| Cookies / sessions | No | Yes |
| Screenshots | No | Yes |
| Typical use | Articles, docs, JSON APIs | Dashboards, SPAs, forms |

A crew that uses the browser for everything is slow and expensive. A crew that only uses HTTP misses
half the modern web. The researcher's prompt encodes the rule above.

---

## 4. Adding a tool

Two steps: a pure function, then an adapter.

```python
# src/llmteam/tools/currency.py
from __future__ import annotations

import time

from llmteam.models import ToolResult


def convert(amount: float, rate: float) -> ToolResult:
    started = time.perf_counter()
    if rate <= 0:
        return ToolResult(tool="currency.convert", ok=False, error="rate must be positive")
    return ToolResult(
        tool="currency.convert",
        ok=True,
        summary=f"{amount} at {rate}",
        data={"value": round(amount * rate, 2)},
        duration_ms=int((time.perf_counter() - started) * 1000),
    )
```

```python
# src/llmteam/tools/registry.py
class ConvertInput(BaseModel):
    amount: float = Field(..., gt=0)
    rate: float = Field(..., gt=0)


class CurrencyTool(_RuntimeTool, BaseTool):
    """Convert an amount with a supplied rate."""

    name: str = "convert_currency"
    description: str = "Convert an amount using an explicit exchange rate. Never guess a rate."
    args_schema: type[BaseModel] = ConvertInput

    def _run(self, amount: float, rate: float) -> str:
        return _dump(convert(amount, rate))


TOOL_CLASSES["convert_currency"] = CurrencyTool
```

Then add `"convert_currency"` to the toolset of the agent that needs it, in `TOOLSETS`.

Rules that keep tools safe:

- Return a `ToolResult`, never raise for expected failures.
- Validate arguments with a pydantic schema; the model reads the schema.
- Put the failure mode in the description ("never guess a rate"), not only in the code.
- Never accept a path, URL or command without a guard (`sandbox.py`, `_assert_public_host`).

---

## 5. Knowledge base (RAG)

`search_knowledge` runs BM25 over `knowledge/**/*.md|txt|rst`.

```bash
mkdir -p knowledge
cat > knowledge/pricing.md <<'EOF'
Enterprise pricing starts at 12,000 EUR per year for 25 seats.
EOF
uv run llmteam run "What is our enterprise pricing?" --depth fast
```

How it works: documents are split into ~900-word windows with 120-word overlap, tokenised with a
small stop-word list, and scored with BM25 (`k1=1.5`, `b=0.75`). No embeddings, no vector database,
no network. For corpora above a few thousand chunks, replace `KnowledgeIndex` with a vector store
that exposes the same `search(query, top_k)` signature — nothing else changes.

---

## 6. Memory

Two kinds, deliberately separate:

| Kind | Storage | Lifetime | Used by |
| --- | --- | --- | --- |
| Run record | `runs/llmteam.sqlite3`, `runs/<id>/` | Permanent | API, CLI, audit |
| Long-term notes | `notes` table, namespaced | Permanent | `remember` / `recall` tools |

CrewAI's own memory is disabled (`memory=False` in `Crew`): it requires an embedder and makes runs
non-deterministic. Notes are explicit, inspectable and cheap.

---

## 7. Prompt design notes

The prompts live in `crew/tasks.py` as task descriptions, and in `crew/agents.py` as role, goal and
backstory. What actually made the crew reliable:

- **State the evidence rule in the task, not the persona.** "Every finding must carry at least one
  citation URL" is a task instruction; backstories are for tone and judgement.
- **Name the failure mode.** "If a page fails, try one alternative and then move on" prevents the
  infinite-retry loop that eats a token budget.
- **Bound the output.** "3–7 key findings", "120–200 words" — unbounded prose is the main cost
  driver.
- **Give the schema, not an example.** `output_pydantic` constrains the model better than any
  JSON sample in a prompt.
