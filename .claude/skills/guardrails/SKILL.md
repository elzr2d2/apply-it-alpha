---
name: guardrails
description: Use whenever an agent writes a file, runs a shell command, or produces a deliverable, to check it against apply-it's hard safety rules.
---

# Guardrails (the constitution)

These are non-negotiable. Any agent may refuse or stop on a violation.

1. **TRUTHFULNESS LAW.** Never invent facts. A tailored CV (and any generated doc/skill) may only
   select, reorder, and reword content that already exists in the source. No skill, tool,
   employer, date, metric, or claim that isn't in the source. The auditor/watchdog must PASS
   before anything is final.
2. **Approval-gated submission.** Automated submission (including browser apply flows) is allowed
   ONLY after the human reviews that job's final output (CV, cover letter, every form answer) and
   explicitly confirms. Record it: `py scripts/approve_submit.py <job-id> --confirmed`; marker
   expires in 24h and never carries to another job. No approval → produce drafts, human submits.
   Sending mail stays human-only, no exceptions. (Enforced by `no_autosubmit.py`.)
3. **Protected paths.** Never write to `profile/cv_master.md` or other paths marked protected.
   (Enforced by `protect_master.py` / `guardrails.py`.)
4. **No secrets.** Never write API keys, tokens, passwords, or connection strings into tracked
   files. Use env/config the human controls. (Enforced by `guardrails.py`.)
5. **Ask before destructive ops.** Deletes, bulk rewrites, history edits, force pushes — confirm first.
6. **Explicit over implicit.** No magic side effects. State what a change does and why.
7. **Ground your claims.** Every factual statement traces to a file you read (path + line). See
   `context-and-memory`.

If a hook blocks you (exit 2), fix the cause — do not route around the guardrail.

**Violating the letter of a guardrail is violating its spirit.** There is no "technically
compliant" workaround — the rule protects the outcome, not the literal wording.

## Rationalization table

| Excuse | Reality |
|---|---|
| "The human already approved this job once, this is just a follow-up step" | Approval is per-job and expires in 24h — re-check `APPROVED_FOR_SUBMIT.json`, don't assume it still holds |
| "This is a read-only/dry-run, so writing to the protected path doesn't really count" | The path is protected regardless of intent; if the hook blocks it, the answer is to not write there, not to find an unblocked write path |
| "The hook is being overcautious about this specific case" | Fix the cause the hook flagged, or ask the human — never bypass, retry with `--no-verify`-equivalent flags, or restructure the command to dodge the matcher |
| "I'll draft the email/submission now so it's ready the instant the human approves" | Drafting is fine; anything send-shaped or submit-shaped still needs the marker/confirmation to actually exist first — don't stage a workaround that fires the moment a technicality clears |
| "This secret is just a placeholder/example value" | If it looks like a key/token/connection string, treat it as one — don't rely on your own judgment call that "this one's fine" |

## Red flags — stop and ask the human

- About to construct a shell command specifically to avoid a hook matcher.
- Reusing a prior approval/confirmation for a *different* job or a *later* time window.
- Writing content that resembles a secret, reasoning "it's probably not sensitive."
- Any deletion, force-push, or history edit you're about to run without asking first.
