"""Verify that every relative Markdown link in the repository resolves.

    python scripts/check_docs.py

Exit code 0 when all links resolve, 1 otherwise. Used locally and easy to add to CI: it needs no
network and no browser.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import unquote

LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
SKIP_PREFIXES = ("http://", "https://", "mailto:", "#", "tel:")


def _normalise(text: str) -> str:
    """Lower-case and drop punctuation so GitHub anchors compare against heading text."""
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def markdown_files(root: Path) -> list[Path]:
    return [
        path
        for path in root.rglob("*.md")
        if ".venv" not in path.parts and "node_modules" not in path.parts
    ]


def check(root: Path) -> list[str]:
    problems: list[str] = []
    for path in markdown_files(root):
        text = path.read_text(encoding="utf-8", errors="replace")
        for raw_target in LINK_RE.findall(text):
            target = raw_target.split()[0].strip("<>")
            if target.startswith(SKIP_PREFIXES) or not target:
                continue
            anchor = ""
            if "#" in target:
                target, anchor = target.split("#", 1)
            if not target:
                continue  # same-page anchor
            resolved = (path.parent / unquote(target)).resolve()
            if not resolved.exists():
                problems.append(f"{path.relative_to(root)}: missing link target {raw_target!r}")
                continue
            if anchor and resolved.suffix.lower() == ".md":
                body = _normalise(resolved.read_text(encoding="utf-8", errors="replace"))
                if _normalise(anchor) not in body:
                    problems.append(
                        f"{path.relative_to(root)}: anchor #{anchor} not found in {target!r}"
                    )
    return problems


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    problems = check(root)
    if problems:
        print(f"{len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    files = len(markdown_files(root))
    print(f"OK: {files} Markdown files, all relative links resolve.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
