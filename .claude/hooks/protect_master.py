#!/usr/bin/env python3
"""PreToolUse: gate writes/edits to the master CV (the source of truth).

Not a hard block anymore: a write to profile/cv_master.md is routed to an explicit
permission prompt (permissionDecision "ask") so the human must approve each change.
"ask" overrides any blanket allow-rule, so the master CV can never be edited silently.
Everything else passes through untouched.
"""
import json, sys

try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)

path = (data.get("tool_input") or {}).get("file_path", "").replace("\\", "/")
if path.endswith("profile/cv_master.md"):
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": (
                "profile/cv_master.md is the protected source of truth for every "
                "tailored CV. Approve only if this change is 100% truthful — nothing "
                "invented. Deny to keep it unchanged."
            ),
        }
    }))
    sys.exit(0)

sys.exit(0)
