# Glossary

Terms used across LLMTeam documentation, prompts and reports.

| Term | Meaning in this project |
| --- | --- |
| **Agent** | A CrewAI actor with a role, a goal, a backstory and a restricted toolset. |
| **Task** | A unit of work assigned to one agent, with an explicit expected output and optional schema. |
| **Crew** | The set of agents and tasks executed together, here in a deterministic sequential process. |
| **Flow** | CrewAI's event-driven orchestration layer, used for intake, quality gating, revision and publication. |
| **Guardrail** | A deterministic check (code, not a model) that can reject and retry a task output. |
| **Tool** | A capability exposed to an agent: search, fetch, browse, read, write, compute, remember. |
| **Brief** | The validated request: topic, audience, language, depth, must-include topics, seed URLs. |
| **Run** | One execution of the pipeline, identified by `run_id`, persisted with metrics and artefacts. |
| **Citation coverage** | Share of key findings backed by at least one source URL. The default gate is 60%. |
| **RAG** | Retrieval-augmented generation; here BM25 retrieval over `knowledge/` injected as context. |
| **SSRF** | Server-side request forgery: tricking the server into calling internal endpoints. |
| **HITL** | Human in the loop; an approval step before publication. |
| **Golden set** | A small versioned list of evaluation cases used as a regression gate in CI. |
