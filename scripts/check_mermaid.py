"""Structural validation of Mermaid blocks in the documentation.

    python scripts/check_mermaid.py

This is a static checker, not a renderer: it verifies the mistakes that actually break diagrams —
unknown diagram type, unbalanced quotes, unbalanced `subgraph`/`end`, unquoted labels containing
characters Mermaid treats as syntax, and empty edge labels. Rendering requires a browser or the
Mermaid CLI (`npx -y @mermaid-js/mermaid-cli`), which this script deliberately does not depend on.

Exit code 0 when every block looks structurally valid, 1 otherwise.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

VALID_TYPES = (
    "flowchart",
    "graph",
    "sequenceDiagram",
    "stateDiagram-v2",
    "stateDiagram",
    "classDiagram",
    "erDiagram",
    "gantt",
    "pie",
    "journey",
    "mindmap",
    "timeline",
)
# Characters that Mermaid parses as syntax when they appear in an unquoted node label.
UNQUOTED_HAZARDS = set("(){}")


def mermaid_blocks(text: str) -> list[str]:
    return [m.group(1) for m in re.finditer(r"```mermaid\n(.*?)```", text, re.S)]


def check_block(block: str) -> list[str]:
    problems: list[str] = []
    lines = [line.rstrip() for line in block.splitlines() if line.strip()]
    if not lines:
        return ["empty block"]

    header = lines[0].strip()
    if not header.startswith(VALID_TYPES):
        problems.append(f"unknown diagram type in first line: {header[:60]!r}")

    if block.count('"') % 2 != 0:
        problems.append("unbalanced double quotes")

    kind = header.split()[0] if header.split() else ""
    if kind in {"flowchart", "graph"}:
        subgraphs = sum(1 for line in lines if line.strip().startswith("subgraph "))
        ends = sum(1 for line in lines if line.strip() == "end")
        if subgraphs != ends:
            problems.append(f"{subgraphs} subgraph(s) but {ends} 'end' line(s)")

    for match in re.finditer(r"\[([^\]\n]*)\]", block):
        label = match.group(1).strip()
        if label.startswith('"') or label.startswith("(") or label.startswith("/"):
            continue
        hazards = sorted(set(label) & UNQUOTED_HAZARDS)
        if hazards:
            problems.append(f"unquoted label {label[:40]!r} contains {''.join(hazards)!r}")

    # Edge labels only exist in flowcharts: in erDiagram `||--o{` is cardinality syntax.
    if kind in {"flowchart", "graph"}:
        for match in re.finditer(r"\|([^|\n]*)\|", block):
            if not match.group(1).strip():
                problems.append("empty edge label | |")

    if kind in {"flowchart", "graph"} and "-->" not in block and "---" not in block:
        problems.append("flowchart has no edges")

    return problems


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    files = [root / "README.md", *sorted((root / "documentation").glob("*.md"))]
    total, findings = 0, []
    for path in files:
        if not path.exists():
            continue
        for index, block in enumerate(mermaid_blocks(path.read_text(encoding="utf-8")), start=1):
            total += 1
            for problem in check_block(block):
                findings.append(f"{path.relative_to(root).as_posix()}#{index}: {problem}")

    if findings:
        print(f"{len(findings)} problem(s) in {total} block(s):")
        for finding in findings:
            print(f"  - {finding}")
        return 1
    print(f"OK: {total} Mermaid blocks across {len(files)} files are structurally valid.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
