"""Offline, deterministic evaluation of report quality."""

from __future__ import annotations

from llmteam.eval.harness import GOLDEN_CASES, EvalResult, evaluate_report, run_evaluation
from llmteam.eval.rubric import RubricScore, score_report

__all__ = [
    "GOLDEN_CASES",
    "EvalResult",
    "RubricScore",
    "evaluate_report",
    "run_evaluation",
    "score_report",
]
