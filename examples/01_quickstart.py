"""Quickstart: produce one cited report.

    python examples/01_quickstart.py "EU AI Act obligations for LLM vendors"

Requires a model key in .env. Pass ``--dry-run`` to validate the wiring without spending tokens.
"""

from __future__ import annotations

import sys

from llmteam.config import get_settings
from llmteam.crew.research_crew import run_research
from llmteam.models import ResearchBrief


def main(topic: str, *, dry_run: bool = False) -> int:
    settings = get_settings()
    brief = ResearchBrief(
        topic=topic,
        audience="compliance leads",
        language="en",
        max_sources=6,
    )
    record = run_research(brief, settings, dry_run=dry_run)

    print(f"status      : {record.status}")
    print(f"run_id      : {record.run_id}")
    print(f"duration    : {record.metrics.duration_ms} ms")
    print(f"tokens      : {record.metrics.input_tokens} in / {record.metrics.output_tokens} out")
    for note in record.guardrail_notes:
        print(f"note        : {note}")

    if record.report is not None:
        print("\n" + record.report.to_markdown()[:2000])
    if record.error:
        print(f"error       : {record.error}", file=sys.stderr)
    return 0 if record.status.value == "succeeded" else 1


if __name__ == "__main__":
    args = [arg for arg in sys.argv[1:] if not arg.startswith("--")]
    if not args:
        print(__doc__)
        raise SystemExit(2)
    raise SystemExit(main(args[0], dry_run="--dry-run" in sys.argv))
