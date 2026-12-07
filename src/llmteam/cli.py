"""Command-line interface.

    llmteam run "EU AI Act obligations for LLM vendors" --depth deep
    llmteam flow "State of agent observability" --audience "platform engineers"
    llmteam doctor
    llmteam serve --port 8000
    llmteam eval --live --limit 1

Exit codes: 0 success, 1 run failed, 2 configuration error, 3 guardrail rejection.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from llmteam import __version__
from llmteam.config import Settings, get_settings
from llmteam.env import bootstrap_console, bootstrap_environment
from llmteam.errors import LLMTeamError
from llmteam.logging import configure_logging
from llmteam.models import Depth, ResearchBrief, RunRecord

# Must run before Rich builds its console: the Windows console defaults to cp1252 and both
# CrewAI and Rich emit non-ASCII characters.
bootstrap_console()

app = typer.Typer(
    name="llmteam",
    help="Multi-agent research and browser-automation platform built on CrewAI.",
    no_args_is_help=True,
    add_completion=False,
    # Required so that `llmteam --version` reaches the callback instead of failing with
    # "Missing command" (Typer only invokes a group callback when a command follows).
    invoke_without_command=True,
)
console = Console()

TopicArg = Annotated[str, typer.Argument(help="The research question or topic.")]
AudienceOpt = Annotated[str, typer.Option("--audience", "-a", help="Who the report is for.")]
LanguageOpt = Annotated[str, typer.Option("--language", "-l", help="Output language code.")]
DepthOpt = Annotated[
    str, typer.Option("--depth", "-d", help="fast | standard | deep")
]


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"LLMTeam {__version__}")
        raise typer.Exit()


@app.callback()
def _root(
    version: Annotated[
        bool, typer.Option("--version", "-V", help="Show the version and exit.", is_eager=True)
    ] = False,
) -> None:
    """Multi-agent research and browser-automation platform built on CrewAI."""
    _version_callback(version)


def _settings() -> Settings:
    settings = get_settings()
    bootstrap_environment(settings.base_dir, telemetry=settings.telemetry_enabled)
    configure_logging(settings.log_level, json_logs=settings.log_json)
    return settings


def _brief(
    topic: str, audience: str, language: str, depth: str, urls: list[str], must: list[str]
) -> ResearchBrief:
    try:
        return ResearchBrief(
            topic=topic,
            audience=audience,
            language=language,
            depth=Depth(depth),
            urls=urls,
            must_include=must,
        )
    except ValueError as exc:
        console.print(f"[red]Invalid brief:[/red] {exc}")
        raise typer.Exit(code=2) from exc


@app.command()
def run(
    topic: TopicArg,
    audience: AudienceOpt = "technical decision makers",
    language: LanguageOpt = "en",
    depth: DepthOpt = "standard",
    url: Annotated[list[str], typer.Option("--url", help="Seed URL to inspect.")] = [],  # noqa: B006
    must: Annotated[list[str], typer.Option("--must", help="Topic that must be covered.")] = [],  # noqa: B006
    dry_run: Annotated[bool, typer.Option("--dry-run", help="Build the crew without calling the model.")] = False,
    as_json: Annotated[bool, typer.Option("--json", help="Print the run record as JSON.")] = False,
    output: Annotated[Path | None, typer.Option("--output", "-o", help="Write the Markdown report here.")] = None,
) -> None:
    """Run the research crew once and print the report."""
    from llmteam.crew.research_crew import run_research

    settings = _settings()
    brief = _brief(topic, audience, language, depth, url, must)

    with console.status("[bold cyan]Running the crew…[/bold cyan]", spinner="dots"):
        record = run_research(brief, settings, dry_run=dry_run)

    if as_json:
        console.print_json(record.model_dump_json())
    else:
        _print_record(record)

    if record.report is not None:
        markdown = record.report.to_markdown()
        if output is not None:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(markdown, encoding="utf-8")
            console.print(f"[green]Report written to[/green] {output}")
        elif not as_json:
            console.print(Panel(markdown[:4000], title="Report", border_style="cyan"))

    if record.status.value == "rejected":
        raise typer.Exit(code=3)
    if record.status.value == "failed":
        raise typer.Exit(code=1)


@app.command()
def flow(
    topic: TopicArg,
    audience: AudienceOpt = "technical decision makers",
    language: LanguageOpt = "en",
    depth: DepthOpt = "standard",
) -> None:
    """Run the full Flow pipeline (intake → research → quality gate → publish)."""
    from llmteam.crew.flow import run_pipeline

    settings = _settings()
    with console.status("[bold cyan]Running the Flow…[/bold cyan]", spinner="dots"):
        state = run_pipeline(
            topic, audience=audience, language=language, depth=depth, settings=settings
        )

    table = Table(title="Flow result", show_header=True, header_style="bold cyan")
    table.add_column("Field")
    table.add_column("Value", overflow="fold")
    table.add_row("run_id", state.run_id or "-")
    table.add_row("status", state.status or "-")
    table.add_row("attempts", str(state.attempts))
    table.add_row("final report", state.final_path or "-")
    console.print(table)
    if state.status != "succeeded":
        raise typer.Exit(code=1)


@app.command()
def doctor() -> None:
    """Check the environment, credentials and optional dependencies."""
    settings = _settings()
    settings.ensure_directories()
    checks: list[tuple[str, bool, str]] = []

    checks.append(("Python >= 3.11", sys.version_info >= (3, 11), sys.version.split()[0]))

    try:
        import crewai

        checks.append(("crewai installed", True, crewai.__version__))
    except ImportError as exc:  # pragma: no cover
        checks.append(("crewai installed", False, str(exc)))

    checks.append(("model credentials", bool(settings.llm_api_key), settings.llm_model))
    checks.append(
        ("search provider", settings.search_provider != "none", settings.search_provider)
    )

    try:
        import playwright  # noqa: F401

        playwright_ok = True
        playwright_note = "installed"
    except ImportError:
        # Square brackets are Rich markup: escape them or they vanish.
        playwright_ok, playwright_note = False, 'pip install "llmteam\\[browser\\]"'
    checks.append(("playwright", playwright_ok, playwright_note))

    browser_dir = settings.base_dir / ".playwright-browsers"
    checks.append(
        (
            "chromium build",
            browser_dir.exists(),
            "llmteam browser install" if not browser_dir.exists() else str(browser_dir),
        )
    )

    for label, path in (
        ("workspace dir", settings.workspace),
        ("runs dir", settings.runs),
        ("artifacts dir", settings.artifacts),
    ):
        writable = _writable(path)
        checks.append((label, writable, str(path)))

    knowledge_files = list(settings.knowledge.glob("*.md")) if settings.knowledge.exists() else []
    checks.append(("knowledge corpus", True, f"{len(knowledge_files)} file(s)"))

    table = Table(title=f"LLMTeam {__version__} — environment", header_style="bold cyan")
    table.add_column("Check")
    table.add_column("Status")
    table.add_column("Detail", overflow="fold")
    for label, ok, detail in checks:
        table.add_row(label, "[green]ok[/green]" if ok else "[red]missing[/red]", str(detail))
    console.print(table)

    hard_failures = [label for label, ok, _ in checks if not ok and label in {"model credentials", "Python >= 3.11", "crewai installed"}]
    if hard_failures:
        console.print(f"[yellow]Action required:[/yellow] {', '.join(hard_failures)}")
        raise typer.Exit(code=2)
    console.print("[green]Ready.[/green]")


@app.command("tools")
def list_tools() -> None:
    """List the tools agents can call."""
    from llmteam.tools.registry import TOOL_CLASSES

    settings = _settings()
    table = Table(title="Available tools", header_style="bold cyan")
    table.add_column("Tool", style="bold")
    table.add_column("Arguments")
    table.add_column("Description", overflow="fold")
    for name in TOOL_CLASSES:
        from llmteam.tools.registry import build_tool

        try:
            instance = build_tool(name, settings)
            args = ", ".join(getattr(instance.args_schema, "model_fields", {}) or {})
            description = str(getattr(instance, "description", ""))[:110]
        except Exception as exc:
            args, description = "-", f"unavailable: {exc}"
        table.add_row(name, args or "-", description)
    console.print(table)


@app.command()
def serve(
    host: Annotated[str | None, typer.Option(help="Bind address.")] = None,
    port: Annotated[int | None, typer.Option(help="TCP port.")] = None,
    reload: Annotated[bool, typer.Option("--reload", help="Auto-reload (development).")] = False,
) -> None:
    """Start the HTTP API (uvicorn)."""
    import uvicorn

    settings = _settings()
    uvicorn.run(
        "llmteam.api.app:create_app",
        factory=True,
        host=host or settings.api_host,
        port=port or settings.api_port,
        reload=reload,
        log_level=settings.log_level.lower(),
    )


@app.command()
def eval(
    live: Annotated[bool, typer.Option("--live", help="Generate reports instead of scoring saved ones.")] = False,
    limit: Annotated[int, typer.Option(help="Maximum cases to evaluate.")] = 5,
    threshold: Annotated[float, typer.Option(help="Passing score (0-10).")] = 6.5,
    save: Annotated[Path | None, typer.Option(help="Write the JSON summary here.")] = None,
) -> None:
    """Score report quality with the deterministic rubric."""
    from llmteam.eval.harness import run_evaluation, save_report

    settings = _settings()
    summary = run_evaluation(settings=settings, live=live, threshold=threshold, limit=limit)

    table = Table(title="Evaluation", header_style="bold cyan")
    table.add_column("Case")
    table.add_column("Score")
    table.add_column("Verdict")
    for item in summary["results"]:
        score = item["score"]["total"] if item["score"] else "-"
        table.add_row(str(item["case_id"]), str(score), "pass" if item["passed"] else "fail")
    console.print(table)
    console.print(
        f"Cases: {summary['cases']} · passed: {summary['passed']} · mean: {summary['mean_score']}"
    )
    if save is not None:
        save_report(summary, save)
        console.print(f"[green]Summary written to[/green] {save}")
    if summary["cases"] == 0:
        console.print("[yellow]No reports found. Run `llmteam run ...` first.[/yellow]")


@app.command()
def show(run_id: TopicArg) -> None:
    """Print a stored run record."""
    from llmteam.memory import Store

    settings = _settings()
    record = Store(settings.runs / "llmteam.sqlite3").get_run(run_id)
    if record is None:
        console.print(f"[red]No run with id {run_id!r}[/red]")
        raise typer.Exit(code=1)
    _print_record(record)
    if record.report is not None:
        console.print(Panel(record.report.to_markdown()[:6000], title=record.report.title))


@app.command()
def runs(limit: Annotated[int, typer.Option(help="How many runs to list.")] = 10) -> None:
    """List recent runs."""
    from llmteam.memory import Store

    settings = _settings()
    records = Store(settings.runs / "llmteam.sqlite3").list_runs(limit=limit)
    table = Table(title="Recent runs", header_style="bold cyan")
    for column in ("run_id", "status", "topic", "duration_ms"):
        table.add_column(column)
    for record in records:
        table.add_row(record.run_id, str(record.status), record.brief.topic[:60], str(record.metrics.duration_ms))
    console.print(table)


browser_app = typer.Typer(help="Manage the Playwright browser used for automation.")
app.add_typer(browser_app, name="browser")


@browser_app.command("install")
def browser_install() -> None:
    """Download Chromium into the repository (``.playwright-browsers/``)."""
    settings = _settings()
    target = settings.base_dir / ".playwright-browsers"
    target.mkdir(parents=True, exist_ok=True)
    try:
        import playwright  # noqa: F401
    except ImportError:
        console.print('[red]Playwright is not installed.[/red] pip install "llmteam[browser]"')
        raise typer.Exit(code=2) from None

    console.print(f"Installing Chromium into [bold]{target}[/bold]…")
    result = subprocess.run(
        [sys.executable, "-m", "playwright", "install", "chromium"],
        env={**_env(), "PLAYWRIGHT_BROWSERS_PATH": str(target)},
        check=False,
    )
    if result.returncode != 0:
        raise typer.Exit(code=result.returncode)
    console.print("[green]Chromium ready.[/green]")


@browser_app.command("check")
def browser_check() -> None:
    """Verify that Chromium can be launched."""
    from llmteam.tools.browser import BrowserSession

    settings = _settings()
    if not shutil.which(sys.executable):  # pragma: no cover - defensive
        console.print("[red]No Python interpreter found.[/red]")
        raise typer.Exit(code=2)
    try:
        with BrowserSession(headless=True, timeout_s=settings.browser_timeout_s) as session:
            session.goto("about:blank")
        console.print("[green]Chromium launches successfully.[/green]")
    except LLMTeamError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc


def _env() -> dict[str, str]:
    import os

    return dict(os.environ)


def _writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def _print_record(record: RunRecord) -> None:
    style = {"succeeded": "green", "failed": "red", "rejected": "yellow"}.get(
        record.status.value, "cyan"
    )
    table = Table(title=f"Run {record.run_id}", header_style="bold cyan")
    table.add_column("Field")
    table.add_column("Value", overflow="fold")
    table.add_row("status", f"[{style}]{record.status.value}[/{style}]")
    table.add_row("topic", record.brief.topic)
    table.add_row("duration", f"{record.metrics.duration_ms} ms")
    table.add_row("tokens", f"{record.metrics.input_tokens} in / {record.metrics.output_tokens} out")
    table.add_row("cost", f"${record.metrics.estimated_cost_usd:.4f}")
    if record.error:
        table.add_row("error", record.error)
    if record.guardrail_notes:
        table.add_row("notes", "\n".join(record.guardrail_notes[:8]))
    console.print(table)


def main() -> None:
    """Console-script entry point."""
    try:
        app()
    except LLMTeamError as exc:
        console.print(f"[red]{exc.message}[/red]")
        if exc.hint:
            console.print(f"[yellow]hint:[/yellow] {exc.hint}")
        raise SystemExit(exc.exit_code) from exc
    except KeyboardInterrupt:  # pragma: no cover
        raise SystemExit(130) from None


if __name__ == "__main__":  # pragma: no cover
    main()
