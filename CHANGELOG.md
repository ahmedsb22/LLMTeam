# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] — 2026-12-07

### Added
- **Agent team** built on CrewAI 1.x: Research Strategist, Web Researcher, Evidence Analyst,
  Report Writer and Quality & Compliance Editor, wired as a five-task sequential crew with
  context passing and structured (`output_pydantic`) deliverables.
- **Browser automation with Playwright**: `browse_page` for JavaScript-heavy pages and
  `run_browser_plan` for multi-step workflows (goto/click/fill/press/select/wait/extract/
  screenshot/scroll/back) executed in a single sandboxed Chromium session.
- **Tool layer**: web search (DuckDuckGo by default, Tavily and Webz.io adapters), hardened HTTP
  fetch with SSRF protection, sandboxed file read/write, opt-in isolated Python execution, and
  long-term memory tools (`remember` / `recall`).
- **Local RAG**: dependency-free BM25 index over `knowledge/` with chunking and provenance.
- **Guardrails**: prompt-injection screening, PII redaction, secret detection, citation-coverage
  validation and a deterministic task-level guardrail with retries.
- **Flow pipeline**: intake → research → quality gate → bounded revision → publish.
- **HTTP API** (FastAPI): queued runs, polling, tool catalogue, health/readiness, Prometheus
  metrics, bearer auth and per-client rate limiting.
- **CLI** (`llmteam`): `run`, `flow`, `doctor`, `tools`, `serve`, `eval`, `show`, `runs`,
  `browser install`, `browser check`.
- **Evaluation harness**: deterministic rubric (grounding, structure, specificity, concision) with
  a versioned golden set and offline/live modes.
- **Documentation**: full manual in `documentation/`, including Mermaid architecture, sequence,
  state and deployment diagrams, a security and compliance mapping, and a commercialisation guide.
- **Engineering**: 107 tests, Ruff and mypy configuration, GitHub Actions CI, Dockerfile and
  Compose deployment, `.env.example`, Makefile.

### Security
- Refuses private, loopback, link-local and cloud-metadata addresses after DNS resolution.
- Path sandboxing for every model-supplied file path, with traversal and symlink protection.
- Code execution disabled by default and isolated (`python -I`, scrubbed environment, timeout).
- Secrets are never logged; `Settings.redacted()` masks credentials.

[1.0.0]: https://github.com/ahmedsb22/LLMTeam/releases/tag/v1.0.0
