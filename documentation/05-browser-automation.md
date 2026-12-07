# 05 — Browser automation

LLMTeam automates the web with **Playwright**. This page explains the choice, documents the two
browser tools and their plan language, and lists what the approach cannot do.

---

## Why not PyAutoGUI or PyWinAuto?

The short version: those libraries drive the **operating system's** mouse, keyboard and window
manager. Playwright drives the **browser's** protocol. For a server-side agent platform, that
difference is decisive.

| Criterion | Playwright | PyAutoGUI | PyWinAuto |
| --- | --- | --- | --- |
| Runs headless | ✅ | ❌ needs a display | ❌ needs a desktop session |
| Runs in Docker / CI | ✅ | ❌ (Xvfb hacks, fragile) | ❌ Windows-only |
| Cross-platform | ✅ Win/macOS/Linux | ⚠️ partial, per-OS quirks | ❌ Windows only |
| Deterministic selectors | ✅ CSS, text, role | ❌ screen coordinates | ⚠️ window/control names |
| Parallel sessions | ✅ per-context isolation | ❌ one cursor | ❌ one desktop |
| Screenshots / PDF | ✅ | ✅ (whole screen) | ✅ (whole screen) |
| Network interception | ✅ | ❌ | ❌ |
| Failure diagnosis | ✅ trace, console, DOM | ❌ pixel guessing | ⚠️ limited |
| Security model | per-session sandbox | full desktop control | full desktop control |

PyAutoGUI and PyWinAuto are the right tools for one thing: automating a **legacy desktop
application** on a workstation a human is sitting at. That is not what this platform does, so they
are deliberately not dependencies. If you need that case, add it as an optional adapter with the same
`ToolResult` contract and keep it out of the server image — see
[§8](#8-when-you-really-need-desktop-gui-automation).

---

## 1. Installation

```bash
uv pip install -e ".[browser]"
uv run llmteam browser install     # Chromium → ./.playwright-browsers
uv run llmteam browser check       # launches once, closes, exits non-zero on failure
```

Playwright itself is ~40 MB; Chromium is ~170 MB compressed. Both stay inside the repository when
installed with the CLI, or inside the image when built with `--build-arg WITH_BROWSER=true`.

If Chromium is missing, `build_tools` logs `tool.skipped` and the crew runs without the two browser
tools. Nothing crashes.

---

## 2. The two tools

### `browse_page` — one page

```python
from llmteam.tools.browser import browse_page

result = browse_page(
    "https://example.com",
    headless=True,
    timeout_s=30,
    max_chars=12000,
    allowed_domains=[],           # empty = any public domain
    screenshot_path=None,
    selector=None,                # optional CSS selector to narrow the extraction
)
print(result.ok, result.data["title"], len(result.data["text"]))
```

Use it when search snippets are not enough and the page needs JavaScript.

### `run_browser_plan` — a workflow

```python
from llmteam.tools.browser import run_automation_plan

plan = [
    {"action": "goto", "url": "https://news.ycombinator.com"},
    {"action": "wait_for", "selector": ".itemlist"},
    {"action": "extract", "selector": ".itemlist", "max_chars": 4000},
    {"action": "screenshot", "name": "hn-front-page"},
]
result = run_automation_plan(plan, artifacts_dir=Path("artifacts"))
```

The whole plan runs in **one** browser session, so cookies, localStorage and navigation state
persist between steps — which is what makes login flows possible.

---

## 3. Plan language

| Action | Fields | Effect |
| --- | --- | --- |
| `goto` | `url` | Navigate (validated against the SSRF guard) |
| `click` | `selector` | Click an element |
| `fill` | `selector`, `value` | Type into an input |
| `press` | `selector`, `key` | Key press, default `Enter` |
| `select` | `selector`, `value` | Choose an option in a `<select>` |
| `wait` | `seconds` | Sleep (use sparingly) |
| `wait_for` | `selector` | Wait until an element exists |
| `extract` | `selector?`, `max_chars?` | Capture text (whole body if no selector) |
| `screenshot` | `name` | Save a PNG to `artifacts/` |
| `scroll` | `pixels` | Scroll the page |
| `back` | – | History back |

Rules enforced before execution:

- At most **40 steps**.
- `goto` requires `url`; `click`, `fill`, `press`, `select`, `wait_for` require `selector`.
- Unknown actions are rejected — a typo cannot leave a session half-way through a workflow.
- `stop_on_error=True` by default; each step's outcome is logged either way.

---

## 4. A realistic recipe: paginate a table

```python
plan = [
    {"action": "goto", "url": "https://example.org/reports"},
    {"action": "wait_for", "selector": "table#results"},
    {"action": "extract", "selector": "table#results", "max_chars": 6000},
    {"action": "click", "selector": "a.next"},
    {"action": "wait_for", "selector": "table#results"},
    {"action": "extract", "selector": "table#results", "max_chars": 6000},
]
```

The tool returns `data["text"]` (the **last** extraction) and `data["log"]` (every step, with
errors). For multi-page collection, prefer several short plans over one long one: a failure is then
localised, and the model gets feedback between pages.

---

## 5. Safety model

```mermaid
flowchart TD
    U["URL from model or brief"] --> P["Parse scheme + host"]
    P -->|not http/https| X["Reject"]
    P --> H{"Host in allowlist?"}
    H -->|allowlist set and host absent| X
    H --> D["DNS resolve"]
    D --> I{"Private, loopback,<br/>link-local, reserved?"}
    I -->|yes| X
    I -->|no| L["Launch / reuse Chromium"]
    L --> N["Navigate with timeout"]
    N --> T["Extract text, cap chars"]
    T --> R["ToolResult with citation"]
```

Additional controls:

- `browser_block_private_networks=true` by default (SSRF protection).
- `browser_allowed_domains` restricts the crew to the sites you approve.
- Text is capped (`browser_max_chars`) so a hostile page cannot blow up the context window.
- Screenshots are written to `artifacts/` only, never returned inline.
- The session is closed in a `finally` block; a crashed step cannot leak a browser process.

---

## 6. Performance and scaling

| Concern | Guidance |
| --- | --- |
| Cold start | ~400 ms per browser launch. For batch work, reuse a `BrowserSession` across pages. |
| Concurrency | One Chromium per worker thread. `RunManager(max_workers=2)` keeps memory bounded; raise it only if you have RAM. |
| Memory | ~150–250 MB per headless Chromium. |
| Blocking | Playwright's sync API cannot run inside an asyncio loop. The API executes runs in a thread pool, which is why this works. |
| Cost | Text extraction is capped; a 12 000-char page is roughly 3 000 tokens. |

---

## 7. Limits you must plan around

- **CAPTCHAs and bot detection.** No stealth plugin is included, and none is recommended: solving
  CAPTCHAs at scale is a terms-of-service question, not a technical one.
- **Two-factor authentication.** Interactive 2FA cannot be automated safely. Use a service account
  or an API instead.
- **Paywalls and logins.** Store credentials in a secret manager, never in a plan, and never in a
  prompt.
- **Anti-bot WAFs.** Respect `robots.txt` and rate limits; identify yourself with
  `LLMTEAM_BROWSER_USER_AGENT`.
- **Legal.** Automated collection is governed by the target's terms, database rights and, in the EU,
  the Data Act and GDPR. This is a product decision, not a library feature.

---

## 8. When you really need desktop GUI automation

If the target is a Windows-only legacy application with no API, Playwright is not the answer.
Add a separate, optional adapter:

1. Put it behind a flag (`LLMTEAM_ALLOW_DESKTOP_AUTOMATION`) and never enable it in the server
   image.
2. Run it on a dedicated interactive Windows host or VM with a locked-down user.
3. Reuse the `ToolResult` contract so the crew does not care which driver executed the step.
4. Do not install `pyautogui`/`pywinauto` as project dependencies: they need a desktop session and
   would break CI and container builds.

This repository intentionally ships without them, and the absence is documented rather than hidden.

---

## 9. Debugging checklist

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `Playwright is not installed` | extra not installed | `uv pip install -e ".[browser]"` |
| `Chromium is not available` | browser not downloaded | `llmteam browser install` |
| `host resolves to a non-public address` | SSRF guard | Use a public URL, or disable the guard knowingly |
| `navigation failed: Timeout` | slow page or wrong `wait_until` | Raise `LLMTEAM_BROWSER_TIMEOUT_S`, or `wait_for` a selector |
| `click failed: ... not visible` | element behind an overlay | `wait_for` the overlay to disappear, then click |
| Empty text | content rendered in a frame or shadow DOM | Use a more specific `selector`, or `fetch_page` for JSON |
| Linux missing `.so` | system libraries | `playwright install-deps chromium` |
