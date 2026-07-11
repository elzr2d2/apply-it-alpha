---
name: apply-it-guardrails
description: Repo safety rules for apply-it. Use before writing files, running shell commands, changing job tracker or generated job artifacts, touching profile data, creating skills/agents/hooks, drafting application materials, or reviewing whether a change violates no-submit, truthfulness, protected-path, or secret-handling rules.
---

# Apply It Guardrails

These rules are the shared safety layer for Claude and Codex. Hooks are defense in depth; obey the rules even if a hook is disabled, untrusted, or not available in the current tool.

## Hard Rules

- Automated submission of a job application is allowed ONLY after the human reviews that job's final output (CV, cover letter, every form answer) and explicitly confirms; record with `py scripts/approve_submit.py <job-id> --confirmed` (24h marker, per-job). Without that approval: produce drafts only; the human submits.
- Never send emails. Sending mail is human-only; no approval marker unlocks it.
- Never scrape job boards.
- Never invent facts. Tailored CVs and generated application materials may only select, reorder, and reword source material from `profile/cv_master.md`.
- Do not write secrets to tracked files. Keep API keys, tokens, passwords, private keys, and connection strings in human-controlled env/config.
- Treat `.env`, `profile/`, `data/jobs.json`, and generated `jobs/` artifacts as sensitive local data.
- Ask before destructive actions: deletes, bulk rewrites, history edits, force pushes, or anything that is hard to undo.

## Protected Writes

Codex must not edit `profile/cv_master.md` directly. That file is the source of truth for truthful CV claims and should be changed only by the human or through an explicit human-approved process.

The Codex hook in `.codex/hooks/protect_master.py` blocks master-CV writes. Claude's hook routes the same file to approval. If a hook is not running, enforce this manually.

`skills-lock.json` and `.git/config` are protected by `.claude/hooks/protected_paths.json` and the Codex guardrail wrapper.

## Hook Expectations

Claude hooks live in `.claude/hooks/`. Codex hooks live in `.codex/hooks.json` and `.codex/hooks/`. Codex project hooks only run after the project `.codex` layer is trusted and the hook definitions are reviewed in `/hooks`.

If `data/jobs.json` or any `meta.json` changes and the dashboard hook does not run, manually run:

```powershell
py scripts/build_dashboard.py
```

## Shell Checks

Before running shell, reject commands that look like Gmail send operations or SMTP send operations (always), and browser automation against apply flows or HTTP POST/PUT calls to job-board submit/apply endpoints unless the command references a job with a fresh `jobs/<id>/APPROVED_FOR_SUBMIT.json` human-approval marker.

Use the Windows `py` launcher for repo Python commands.
