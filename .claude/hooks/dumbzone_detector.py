#!/usr/bin/env python3
"""UserPromptSubmit: warn when the session is drifting into the 'dumb zone'.

Based on Matt Pocock's smart-zone / dumb-zone idea: an agent reasons sharply
early in a session, then degrades as the context window fills (the drop-off
commonly begins ~125K-150K tokens on frontier models; noticeable past ~100K).
The cause is a fixed per-token attention budget competing with an ever-growing
window. The fix is to REMOVE context (/clear, /compact, fresh session), not add
more. This hook nudges the human before the quality drop-off bites.

It measures the *actual* prompt size from the transcript's most recent assistant
turn (input + cache tokens) rather than guessing from characters. Thresholds are
env-overridable so behaviour can be tuned without editing code:
  DUMBZONE_WARN_AT   (default 100000)  approaching the dumb zone
  DUMBZONE_LIMIT_AT  (default 150000)  deep in the dumb zone
"""
import json, os, sys

WARN_AT  = int(os.environ.get("DUMBZONE_WARN_AT",  "100000"))
LIMIT_AT = int(os.environ.get("DUMBZONE_LIMIT_AT", "150000"))


def context_tokens(transcript_path: str):
    """Total input size of the most recent assistant turn, or None."""
    try:
        with open(transcript_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except OSError:
        return None
    for line in reversed(lines):
        line = line.strip()
        if not line:
            continue
        try:
            evt = json.loads(line)
        except json.JSONDecodeError:
            continue
        usage = (evt.get("message") or {}).get("usage")
        if isinstance(usage, dict):
            return (usage.get("input_tokens", 0)
                    + usage.get("cache_read_input_tokens", 0)
                    + usage.get("cache_creation_input_tokens", 0))
    return None


def gauge(tokens: int, width: int = 14) -> str:
    """A horizontal bar of context usage that grades green -> red as it fills.

    Each filled cell is coloured by how close its slice of the context is to the
    dumb-zone line (LIMIT_AT): 🟩 safe -> 🟨 -> 🟧 -> 🟥 past the line. Remaining
    headroom is shown as ⬜. Emoji squares are used (not ANSI colour codes) so the
    gradient renders as real colour wherever the warning is shown."""
    nice_max = (max(tokens, LIMIT_AT) // 50000 + 1) * 50000
    fill = max(0, min(width, round(tokens / nice_max * width)))

    cells = []
    for i in range(width):
        if i >= fill:
            cells.append("⬜")  # ⬜ remaining headroom
            continue
        f = ((i + 0.5) / width * nice_max) / LIMIT_AT  # 1.0 == dumb-zone line
        if f < 0.5:
            cells.append("\U0001F7E9")  # 🟩
        elif f < 0.8:
            cells.append("\U0001F7E8")  # 🟨
        elif f < 1.0:
            cells.append("\U0001F7E7")  # 🟧
        else:
            cells.append("\U0001F7E5")  # 🟥
    return f"{''.join(cells)}  ~{tokens // 1000}K / dumb ≥{LIMIT_AT // 1000}K"


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)

    tokens = context_tokens(data.get("transcript_path", ""))
    if tokens is None or tokens < WARN_AT:
        sys.exit(0)  # smart zone (or unmeasurable) — stay quiet

    k = tokens // 1000
    limit_k = LIMIT_AT // 1000
    chart = gauge(tokens)
    if tokens >= LIMIT_AT:
        user_msg = (f"\U0001F534 Dumb zone: ~{k}K tokens of context. Reasoning "
                    f"quality degrades sharply past ~{limit_k}K (Matt Pocock's "
                    f"'dumb zone'). Strongly consider /clear or a fresh session "
                    f"before continuing.\n{chart}")
        ctx = (f"CONTEXT WARNING: this session is deep in the 'dumb zone' "
               f"(~{k}K tokens). Instruction-following and code quality degrade "
               f"here. Prefer finishing or handing off the current task and "
               f"suggest the human /clear or start a fresh session rather than "
               f"beginning new work in this window.")
    else:
        user_msg = (f"\U0001F7E1 Approaching the dumb zone: ~{k}K tokens of "
                    f"context (degradation typically begins ~{limit_k}K). Good "
                    f"moment to wrap up this task or /clear before the next one."
                    f"\n{chart}")
        ctx = (f"CONTEXT NOTE: session context is ~{k}K tokens, nearing the "
               f"dumb-zone threshold. Keep scope tight; a /clear between tasks "
               f"will keep responses sharp.")

    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": ctx,
        },
        "systemMessage": user_msg,
    }))
    sys.exit(0)


if __name__ == "__main__":
    main()
