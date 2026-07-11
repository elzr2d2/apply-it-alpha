---
name: context-and-memory
description: Use before asserting any factual claim, or during long-running/multi-session work where state must survive a context gap.
---

# Context, memory & anti-illusion

Agents drift: they assert things that were never true, or that were true 50 turns ago and aren't
now (context decay). These rules keep claims honest.

## Anti-hallucination
- **Cite or don't claim.** Every factual statement about the repo traces to a file you actually
  read — path + line. If you can't point to it, say "unverified" and go check.
- **Verify before asserting.** Ran the command? Read the file? If not, you're guessing — label it.
- **Don't restate assumptions as facts.** "The script probably does X" is not "the script does X".
- **TRUTHFULNESS LAW** governs generated docs/CVs: select/reorder/reword only real content; invent
  nothing (see `guardrails`).

## Memory (fight context decay)
- **State lives on disk, not in the window.** The plan, task list, and handoff notes are the memory
  — the transcript is volatile. Write decisions down (`.planning/`, task state, `meta.json`).
- **Re-ground after a gap.** Returning to a task or a fresh session: re-read the plan and the
  current file state before acting. Don't trust remembered details.
- **One source of truth per fact.** When notes and code disagree, the code (freshly read) wins;
  update the notes.
- **Checkpoint loops.** Record attempt count + last error so a loop can resume (see `agent-loops`).
