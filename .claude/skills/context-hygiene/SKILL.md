---
name: context-hygiene
description: Use when a session is getting long, context feels crowded, or the dumbzone_detector hook warning fires.
---

# Context hygiene

The `dumbzone_detector` hook *detects* the problem (context filling toward the ~125K-150K "dumb
zone" where reasoning degrades — Matt Pocock's smart/dumb zone). This skill is what to *do*.

- **Remove context, don't add it.** The fix is `/clear`, `/compact`, or a fresh session — not
  pushing more in. Attention budget is fixed per token; a fuller window means each token gets less.
- **`/clear` between unrelated tasks.** Finish one job, clear, start the next in a clean window.
  Don't carry an old task's transcript into a new one.
- **Hand off to disk before clearing.** Write current state — plan, subtask, files touched, next
  step — to a file (see `context-and-memory` and `.agents/skills/handoff/`) so the next session
  resumes without re-deriving.
- **Keep scope tight.** One pipeline run per session where you can. Don't re-read huge files you
  already summarized; work from notes.
- **Heed the gauge.** 🟡 near the line → wrap up / clear soon. 🔴 past it → stop new work; finish or
  hand off now, then clear.
- **Agentic path past the gauge: auto-loop.** With auto-loop enabled
  (`py scripts/agent_loop.py --enable-autoloop`, or `APPLYIT_AUTO_LOOP=1`), the
  `stop_dumbzone_handoff.py` Stop hook takes over past the dumbzone: it demands a handoff, then
  spawns `scripts/agent_loop.py`, which loops fresh headless `claude -p` sessions from
  `handoff.md` until done/blocked/caps. Manual start:
  `py scripts/agent_loop.py --task "<goal>" --run-id <slug>`. Default is off — the hook only warns.
