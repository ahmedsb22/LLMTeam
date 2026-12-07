"""Guardrails: the deterministic safety layer around the LLM.

Three checks run on every request:

1. **Input screening** — prompt-injection markers, oversized payloads, embedded secrets.
2. **PII handling** — emails, phone numbers, IBANs and card-like numbers are redacted before
   they ever reach a provider, so customer data does not leave the perimeter.
3. **Output validation** — the report must be structurally valid, free of leaked secrets and
   cite enough of its findings (grounding check), otherwise the run is rejected.

Guardrails are pure functions with no model calls: they are cheap, testable and auditable,
which is what commercial deployments actually require.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from llmteam.errors import GuardrailViolation
from llmteam.models import ResearchBrief, ResearchReport

# Patterns that strongly suggest an attempt to hijack the agent's instructions.
INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+(instructions|prompts)", re.I),
    re.compile(r"disregard\s+(your\s+)?(system|developer)\s+(prompt|message)", re.I),
    re.compile(r"reveal\s+(your\s+)?(system\s+prompt|hidden\s+instructions)", re.I),
    re.compile(r"you\s+are\s+now\s+(DAN|developer\s+mode|unrestricted)", re.I),
    re.compile(r"</?(system|assistant)>", re.I),
    re.compile(r"begin\s+new\s+(instructions|persona)", re.I),
)

PII_PATTERNS: dict[str, re.Pattern[str]] = {
    "email": re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]{2,}\b"),
    "phone": re.compile(r"(?<!\d)(?:\+\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)[\s.-]?)?\d{3}[\s.-]?\d{3}[\s.-]?\d{3,4}(?!\d)"),
    "iban": re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{10,30}\b"),
    "card": re.compile(r"\b(?:\d[ -]?){13,19}\b"),
}

SECRET_PATTERNS: dict[str, re.Pattern[str]] = {
    "openai_key": re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"),
    "aws_key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "github_token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    "private_key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "jwt": re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
}


@dataclass(slots=True)
class GuardrailReport:
    """Outcome of a guardrail pass."""

    passed: bool = True
    notes: list[str] = field(default_factory=list)
    sanitized_text: str = ""
    violations: list[str] = field(default_factory=list)

    def reject(self, reason: str) -> None:
        self.passed = False
        self.violations.append(reason)


def find_secrets(text: str) -> list[str]:
    """Return the names of credential patterns detected in ``text``."""
    return [name for name, pattern in SECRET_PATTERNS.items() if pattern.search(text)]


def redact_pii(text: str) -> tuple[str, list[str]]:
    """Replace PII with stable placeholders; returns the text and the kinds redacted."""
    redacted: list[str] = []
    result = text
    for name, pattern in PII_PATTERNS.items():
        if pattern.search(result):
            redacted.append(name)
            result = pattern.sub(f"[REDACTED_{name.upper()}]", result)
    return result, redacted


def screen_input(text: str, *, max_chars: int = 8000, block_injection: bool = True) -> GuardrailReport:
    """Validate and sanitise untrusted user input."""
    report = GuardrailReport(sanitized_text=text)

    if not text.strip():
        report.reject("empty input")
        return report

    if len(text) > max_chars:
        report.reject(f"input too long ({len(text)} > {max_chars} characters)")
        return report

    secrets = find_secrets(text)
    if secrets:
        report.reject(f"input contains credentials: {', '.join(secrets)}")
        return report

    if block_injection:
        for pattern in INJECTION_PATTERNS:
            if pattern.search(text):
                report.reject(f"possible prompt injection: {pattern.pattern!r}")
                break

    if not report.passed:
        return report

    sanitized, redacted = redact_pii(text)
    report.sanitized_text = sanitized
    if redacted:
        report.notes.append(f"redacted PII: {', '.join(redacted)}")
    return report


def citation_coverage(report: ResearchReport) -> float:
    """Share of findings backed by at least one source URL (0.0–1.0)."""
    if not report.key_findings:
        return 0.0
    backed = sum(1 for finding in report.key_findings if finding.citation_urls)
    return backed / len(report.key_findings)


def validate_report(
    report: ResearchReport,
    brief: ResearchBrief,
    *,
    min_coverage: float = 0.6,
    require_citations: bool = True,
) -> GuardrailReport:
    """Check the deliverable before it is returned to the caller."""
    result = GuardrailReport(passed=True)

    if len(report.executive_summary.split()) < 25:
        result.reject("executive summary is too short to be actionable")
    if not report.key_findings:
        result.reject("report contains no key findings")
    if len(report.citations) < 2:
        result.reject("report must cite at least two sources")

    coverage = citation_coverage(report)
    if require_citations and coverage < min_coverage:
        result.reject(
            f"citation coverage {coverage:.0%} is below the {min_coverage:.0%} threshold"
        )

    leaked = find_secrets(report.model_dump_json())
    if leaked:
        result.reject(f"report leaks credentials: {', '.join(leaked)}")

    missing = [item for item in brief.must_include if item.lower() not in report.model_dump_json().lower()]
    if missing:
        result.notes.append(f"requested topics not explicitly covered: {', '.join(missing)}")

    result.notes.append(f"citation coverage {coverage:.0%}")
    return result


def enforce(report: GuardrailReport) -> None:
    """Raise :class:`GuardrailViolation` when a guardrail pass failed."""
    if not report.passed:
        raise GuardrailViolation(
            "; ".join(report.violations),
            hint="Adjust the brief, or relax the policy in LLMTEAM_* settings.",
        )
