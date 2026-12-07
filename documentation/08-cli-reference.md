# 08 — CLI reference

`llmteam` is installed as a console script; `python -m llmteam` is equivalent.

```bash
llmteam --help
llmteam <command> --help
```

---

## 1. Commands at a glance

| Command | Purpose |
| --- | --- |
| `run` | Execute the research crew once |
| `flow` | Execute the full Flow pipeline (intake → gate → revise → publish) |
| `doctor` | Check environment, credentials, optional dependencies |
| `tools` | List available tools and their arguments |
| `serve` | Start the FastAPI service |
| `eval` | Score reports with the deterministic rubric |
| `show` | Print a stored run record and its report |
| `runs` | List recent runs |
| `browser install` / `browser check` | Install / verify Chromium |

Exit codes: `0` success · `1` run failed · `2` configuration error · `3` guardrail rejection.

---

## 2. `llmteam run`

```bash
llmteam run "EU AI Act obligations for LLM vendors" \
  --audience "compliance leads" \
  --language en \
  --depth standard \
  --url https://eur-lex.europa.eu/eli/reg/2024/1689/oj \
  --must transparency \
  --output report.md
```

| Flag | Default | Purpose |
| --- | --- | --- |
| `TOPIC` | – | Required positional argument |
| `--audience, -a` | `technical decision makers` | Target reader |
| `--language, -l` | `en` | Output language |
| `--depth, -d` | `standard` | `fast`, `standard`, `deep` |
| `--url` | – | Repeatable seed URL |
| `--must` | – | Repeatable must-cover topic |
| `--dry-run` | off | Build the crew without calling the provider |
| `--json` | off | Print the whole `RunRecord` as JSON |
| `--output, -o` | – | Write the Markdown report to a file |

Useful invocations:

```bash
# Free wiring check — no tokens spent
llmteam run "Agent observability patterns" --dry-run

# Machine-readable output for a pipeline
llmteam run "RAG cost drivers" --json > run.json

# French deliverable
llmteam run "Obligations de l'AI Act pour les fournisseurs de LLM" --language fr
```

---

## 3. `llmteam flow`

```bash
llmteam flow "State of agent observability" --audience "platform engineers"
```

Runs the Flow: input validation → crew → quality gate → at most one revision → publication to
`runs/<run_id>/final.md`. Prints run id, status, attempts and the final path. Exits `1` if the
status is not `succeeded`.

---

## 4. `llmteam doctor`

```bash
llmteam doctor
```

Checks Python version, CrewAI import and version, model credentials, search provider, Playwright,
Chromium build, writability of `workspace/`, `runs/`, `artifacts/`, and the knowledge corpus size.
Exits `2` when a hard requirement (credentials, Python, CrewAI) is missing.

---

## 5. `llmteam tools`

```bash
llmteam tools
```

Prints every registered tool with its arguments and truncated description. Tools whose optional
dependency is absent are reported as `unavailable` rather than crashing the command.

---

## 6. `llmteam serve`

```bash
llmteam serve --host 0.0.0.0 --port 8000
llmteam serve --reload            # development
```

Uses uvicorn with the application factory, so each worker gets its own `RunManager`.

---

## 7. `llmteam eval`

```bash
llmteam eval                                  # score saved reports
llmteam eval --live --limit 1 --threshold 7   # generate and score (costs tokens)
llmteam eval --save artifacts/eval.json
```

| Flag | Default | Purpose |
| --- | --- | --- |
| `--live` | off | Generate reports instead of scoring saved ones |
| `--limit` | `5` | Maximum cases |
| `--threshold` | `6.5` | Passing score out of 10 |
| `--save` | – | Write the JSON summary |

---

## 8. `llmteam show` / `llmteam runs`

```bash
llmteam runs --limit 20
llmteam show eu-ai-act-obligations-for-llm-vendors-9f2c1a0e-1765118400
```

`show` prints status, timing, tokens, cost estimate, guardrail notes, then the report.

---

## 9. `llmteam browser`

```bash
llmteam browser install     # downloads Chromium into ./.playwright-browsers
llmteam browser check       # launches it once and closes
```

`install` needs the `browser` extra; `check` exits `1` if Chromium cannot start and prints the
actionable hint.

---

## 10. Recipes

**Daily brief as a cron job**

```bash
0 7 * * 1-5 cd /srv/LLMTeam && uv run llmteam run "Daily AI regulation update" \
  --output "reports/$(date +\%F).md"
```

**Pre-release gate**

```bash
uv run pytest -q && uv run llmteam eval --threshold 7 || exit 1
```

**Container health**

```bash
docker run --rm llmteam:1.0.0 llmteam doctor
```
