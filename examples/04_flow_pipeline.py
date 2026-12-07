"""Run the Flow pipeline (intake → research → quality gate → publish).

    python examples/04_flow_pipeline.py "State of agent observability"

The Flow adds what a bare crew does not have: input validation, a quality gate, one bounded
revision round and a publication step that writes ``runs/<id>/final.md``.
"""

from __future__ import annotations

import sys

from llmteam.crew.flow import run_pipeline
from llmteam.logging import configure_logging


def main(topic: str) -> int:
    configure_logging("INFO", json_logs=False)
    state = run_pipeline(topic, audience="platform engineers", language="en", depth="standard")
    print(f"run_id    : {state.run_id}")
    print(f"status    : {state.status}")
    print(f"attempts  : {state.attempts}")
    print(f"final file: {state.final_path or '(not published)'}")
    return 0 if state.status == "succeeded" else 1


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(2)
    raise SystemExit(main(sys.argv[1]))
