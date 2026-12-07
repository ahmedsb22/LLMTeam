"""Event-driven pipeline built on CrewAI Flows.

The crew answers "how do specialists collaborate on one deliverable"; the Flow answers "what
happens around that deliverable in production": intake screening, execution, an automatic
quality gate, one bounded revision round, and publication. Every step is a separate method, so
each one is observable, retryable and testable in isolation.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from llmteam.config import Settings, get_settings
from llmteam.crew.research_crew import run_research
from llmteam.env import bootstrap_environment
from llmteam.logging import bind_run, get_logger
from llmteam.memory import Store
from llmteam.models import Depth, ResearchBrief, RunRecord, RunStatus

log = get_logger(__name__)


class ResearchFlowState(BaseModel):
    """Mutable state carried between Flow steps (must stay JSON-serialisable)."""

    topic: str = ""
    audience: str = "technical decision makers"
    language: str = "en"
    depth: str = "standard"
    run_id: str = ""
    status: str = ""
    attempts: int = 0
    max_attempts: int = 2
    issues: list[str] = Field(default_factory=list)
    report_markdown: str = ""
    final_path: str = ""


class ResearchFlow:
    """Factory returning a configured CrewAI ``Flow`` subclass.

    Built lazily because ``Flow`` subclasses are created per settings instance.
    """

    @staticmethod
    def build(settings: Settings | None = None, *, store: Store | None = None) -> Any:
        from crewai.flow.flow import Flow, listen, router, start

        resolved: Settings = settings or get_settings()
        bootstrap_environment(resolved.base_dir, telemetry=resolved.telemetry_enabled)

        class _Flow(Flow[ResearchFlowState]):
            """intake → research → quality gate → (revise) → publish."""

            def _brief(self) -> ResearchBrief:
                return ResearchBrief(
                    topic=self.state.topic,
                    audience=self.state.audience,
                    language=self.state.language,
                    depth=Depth(self.state.depth),
                )

            def _execute(self) -> RunRecord:
                record = run_research(self._brief(), resolved, store=store)
                self.state.run_id = record.run_id
                self.state.status = str(record.status)
                self.state.issues = list(record.guardrail_notes)
                if record.report is not None:
                    self.state.report_markdown = record.report.to_markdown()
                bind_run(record.run_id)
                return record

            @start()
            def intake(self) -> str:
                """Validate the request before spending a single token."""
                if len(self.state.topic.strip()) < 3:
                    raise ValueError("topic must contain at least 3 characters")
                log.info("flow.intake", topic=self.state.topic)
                return self.state.topic

            @listen(intake)
            def research(self) -> str:
                """Run the five-agent crew."""
                record = self._execute()
                log.info("flow.research", status=str(record.status), run_id=record.run_id)
                return str(record.status)

            @router(research)
            def quality_gate(self) -> str:
                """Route to publication or to one revision round."""
                passed = self.state.status == str(RunStatus.SUCCEEDED)
                if passed or self.state.attempts >= self.state.max_attempts:
                    return "publish"
                self.state.attempts += 1
                return "revise"

            @listen("revise")
            def revision_round(self) -> str:
                """Re-run once, with the previous issues folded into the brief."""
                log.info("flow.revise", attempt=self.state.attempts, issues=len(self.state.issues))
                self.state.topic = self.state.topic + " (address: " + "; ".join(self.state.issues[:3]) + ")"
                record = self._execute()
                return str(record.status)

            @router(revision_round)
            def after_revision(self) -> str:
                return "publish"

            @listen("publish")
            def publish_report(self) -> str:
                """Write the final Markdown next to the run record."""
                if not self.state.report_markdown:
                    log.warning("flow.publish_empty", run_id=self.state.run_id)
                    return ""
                target = resolved.runs / self.state.run_id / "final.md"
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(self.state.report_markdown, encoding="utf-8")
                self.state.final_path = str(target)
                log.info("flow.published", path=str(target))
                return str(target)

        return _Flow()


def run_pipeline(
    topic: str,
    *,
    audience: str = "technical decision makers",
    language: str = "en",
    depth: str = "standard",
    settings: Settings | None = None,
) -> ResearchFlowState:
    """Convenience wrapper: build the Flow, seed the state, execute it."""
    flow = ResearchFlow.build(settings)
    flow.state.topic = topic
    flow.state.audience = audience
    flow.state.language = language
    flow.state.depth = depth
    flow.kickoff()
    return flow.state
