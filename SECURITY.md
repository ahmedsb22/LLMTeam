# Security Policy

## Supported versions

| Version | Supported |
| ------- | --------- |
| 1.x     | Yes       |

## Reporting a vulnerability

Do not open a public issue. Use GitHub's private vulnerability reporting on this repository
(Security → Report a vulnerability), or contact the maintainers privately. You can expect an
acknowledgement within 3 business days and a remediation plan within 10.

Please include: affected version, reproduction steps, impact, and any suggested fix.

## Threat model in one page

LLMTeam executes model-generated instructions, so every input is treated as hostile.

| Threat | Mitigation |
| ------ | ---------- |
| Prompt injection through fetched pages or the brief | Injection pattern screening, per-agent tool least-privilege, deterministic output guardrails, no shell access by default |
| SSRF against internal services or cloud metadata | Post-DNS validation rejecting private/loopback/link-local/reserved addresses; optional domain allowlist |
| Path traversal / arbitrary file write | All paths resolved under the workspace; traversal and symlink escapes rejected; extension allowlist; size caps |
| Arbitrary code execution | Disabled by default; when enabled, isolated `python -I` subprocess, scrubbed env, wall-clock timeout, output cap |
| Secret leakage in logs or reports | Secrets never logged; `Settings.redacted()`; report scan for credential patterns before publication |
| PII leaving the perimeter | Email/phone/IBAN/card redaction before any provider call |
| Cost runaway | `max_rpm`, `max_iterations`, task retry caps, per-client rate limiting, run metrics with token and cost estimates |
| Unauthorised API use | Bearer tokens when `LLMTEAM_API_KEYS` is set; readiness endpoint reports whether auth is enabled |

## Hardening checklist for production

- [ ] Set `LLMTEAM_API_KEYS` and terminate TLS in front of the API.
- [ ] Keep `LLMTEAM_ALLOW_CODE_EXECUTION=false` unless you run it in a disposable container.
- [ ] Set `LLMTEAM_BROWSER_ALLOWED_DOMAINS` to the domains you actually need.
- [ ] Store `.env` in a secret manager; never in the image.
- [ ] Ship logs and traces to a system with retention you can defend to a customer.
- [ ] Run `llmteam eval` in CI so a prompt change cannot silently degrade quality.
