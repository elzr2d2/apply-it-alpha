#!/usr/bin/env python3
"""PreToolUse (Write|Edit): enforce the guardrails constitution on file writes.

Blocks (exit code 2) two things:
  1. Writes to protected paths (configurable in protected_paths.json; master CV always).
  2. Obvious secrets landing in tracked files (API keys, tokens, private keys, conn strings).

Generalizes protect_master.py. Detection is deliberately conservative — it warns loudly and
blocks only high-confidence secret shapes to avoid false positives on normal code.
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))

# profile/cv_master.md is intentionally NOT hard-blocked here — protect_master.py
# routes it to a permission prompt (approval-gated write) instead. Keep other paths hard.
DEFAULT_BLOCKED = []

SECRET_PATTERNS = [
    (r"AKIA[0-9A-Z]{16}", "AWS access key id"),
    (r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----", "private key"),
    (r"sk-[A-Za-z0-9]{20,}", "OpenAI-style secret key"),
    (r"sk-ant-[A-Za-z0-9_\-]{20,}", "Anthropic API key"),
    (r"gh[pousr]_[A-Za-z0-9]{20,}", "GitHub token"),
    (r"xox[baprs]-[A-Za-z0-9-]{10,}", "Slack token"),
    (r"(?i)(?:password|passwd|pwd|secret|token|api[_-]?key)\s*[:=]\s*['\"][^'\"]{8,}['\"]",
     "hardcoded credential"),
]


def blocked_suffixes():
    try:
        with open(os.path.join(HERE, "protected_paths.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        return cfg.get("blocked_write_suffixes", DEFAULT_BLOCKED) or DEFAULT_BLOCKED
    except (OSError, json.JSONDecodeError):
        return DEFAULT_BLOCKED


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)

    tool_input = data.get("tool_input") or {}
    path = str(tool_input.get("file_path", "")).replace("\\", "/")

    for suffix in blocked_suffixes():
        if path.endswith(suffix):
            print(f"Blocked: {suffix} is a protected path. Do not write to it.", file=sys.stderr)
            sys.exit(2)

    content = tool_input.get("content") or tool_input.get("new_string") or ""
    for pattern, label in SECRET_PATTERNS:
        if re.search(pattern, content):
            print(f"Blocked: looks like a {label} in the write to {path or 'a file'}. "
                  f"Secrets must not land in tracked files — use env/config instead.",
                  file=sys.stderr)
            sys.exit(2)

    sys.exit(0)


if __name__ == "__main__":
    main()
