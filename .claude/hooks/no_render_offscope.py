#!/usr/bin/env python3
"""PreToolUse (Bash): block off-scope headless-browser automation (ADR-0005).

Policy (ADR-0005): programmatic discovery and liveness checks stay inside the sanctioned lane —
`py scripts/verify_lead.py <url>` and the `sources/liveness` (a.k.a. `sources.liveness`) module.
Ad-hoc headless-browser automation (Playwright test/codegen runs, Puppeteer, Selenium, raw
WebDriver, or a bare `--headless` Chrome/Chromium invocation) against job sites is off-scope and
blocked. Installing the Playwright browser binaries themselves (`playwright install`, including via
`py -m playwright install ...`) is a dependency-setup step, not automation, and stays allowed.

This hook only sees shell commands run via Bash; it does not see MCP tool calls.
"""
import json
import re
import sys

# Checked FIRST: references to the sanctioned lane, or playwright dependency install, always allow.
ALLOW_PATTERNS = [
    (r"scripts[/\\]verify_lead\.py", "sanctioned verify_lead script"),
    (r"(?i)sources[/.]liveness", "sanctioned liveness module"),
    (r"(?i)\bplaywright\s+install\b", "playwright dependency install"),
]

# Checked only if no allow-pattern matched: off-scope headless-browser automation, blocked.
PATTERNS = [
    (r"(?i)\bplaywright\b", "Playwright browser automation"),
    (r"(?i)\bpuppeteer", "Puppeteer browser automation"),
    (r"(?i)\bselenium\b", "Selenium browser automation"),
    (r"(?i)\bwebdriver\b", "WebDriver browser automation"),
    (r"(?i)chromium.*--headless|--headless.*chromium", "headless Chromium invocation"),
    (r"(?i)chrome.*--headless|--headless.*chrome", "headless Chrome invocation"),
]


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)

    cmd = str((data.get("tool_input") or {}).get("command", ""))

    for pattern, _label in ALLOW_PATTERNS:
        if re.search(pattern, cmd):
            sys.exit(0)

    for pattern, label in PATTERNS:
        if re.search(pattern, cmd):
            print(f"Blocked: command looks like {label}. Off-scope headless browser use is "
                  f"blocked by ADR-0005; the sanctioned entry point is "
                  f"`py scripts/verify_lead.py <url>`. `playwright install` is allowed.",
                  file=sys.stderr)
            sys.exit(2)

    sys.exit(0)


if __name__ == "__main__":
    main()
