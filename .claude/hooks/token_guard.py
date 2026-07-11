#!/usr/bin/env python3
"""UserPromptSubmit: nudge toward cheaper models / a fresh session when cumulative token
spend crosses a soft budget.

Companion to dumbzone_detector.py. Where dumbzone watches the *current* context size (quality),
this watches *cumulative* spend across the session (cost/time). It sums output tokens over every
assistant turn in the transcript as a spend proxy and warns past a soft budget. It NEVER blocks.

  TOKENGUARD_WARN_AT   (default 400000)  soft budget: consider downshifting / clearing
"""
import json, os, sys

WARN_AT = int(os.environ.get("TOKENGUARD_WARN_AT", "400000"))


def cumulative_output_tokens(transcript_path: str):
    """Sum of output_tokens across all assistant turns, or None if unreadable."""
    try:
        with open(transcript_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except OSError:
        return None
    total = 0
    seen = False
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            evt = json.loads(line)
        except json.JSONDecodeError:
            continue
        usage = (evt.get("message") or {}).get("usage")
        if isinstance(usage, dict):
            total += usage.get("output_tokens", 0)
            seen = True
    return total if seen else None


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)

    tokens = cumulative_output_tokens(data.get("transcript_path", ""))
    if tokens is None or tokens < WARN_AT:
        sys.exit(0)  # under budget (or unmeasurable) — stay quiet

    k = tokens // 1000
    budget_k = WARN_AT // 1000
    user_msg = (f"\U0001F4B0 Token budget: ~{k}K output tokens this session "
                f"(soft budget {budget_k}K). Consider downshifting mechanics to haiku/runner, "
                f"summarizing before handoff, or /clear-ing before the next task.")
    ctx = (f"COST NOTE: session has spent ~{k}K output tokens (soft budget {budget_k}K). "
           f"Prefer cheaper models for mechanical work and avoid speculative sub-agent fan-out; "
           f"see the token-guard skill.")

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
