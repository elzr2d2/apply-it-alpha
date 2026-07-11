---
description: Run the development pipeline for a code task (architect -> builder -> watchdog).
---

Run the development pipeline for this task: $ARGUMENTS

Follow the build pipeline (see the `workflows` skill and CLAUDE.md):
1. Delegate to the **architect** subagent → get a plan: goal + done-signal, ordered subtasks,
   files to touch, risks/guardrails, and how each subtask will be verified. Architect never edits.
2. For each subtask, delegate to the **builder** (one vertical slice at a time; tests-first when
   behavior is testable). Use **runner** for mechanical trivia and **test-engineer** for coverage.
3. Delegate to the **watchdog** → independent PASS/FAIL audit against the plan + `guardrails`.
   On FAIL, return to builder with the violation list. Repeat under the `agent-loops` policy
   (max 3 iterations per subtask, then escalate). After each watchdog verdict, log one episode
   yourself (a hook can't see a subagent verdict):

   ```bash
   py scripts/episodes.py --stage build --signal watchdog {--pass|--fail} \
     --detail "<one-line verdict summary>" \
     --input-ref "<plan or changed-file ref>" --run-id <task-slug>
   ```

   `--fail` on every FAIL (the record `reflector` learns from); `--pass` on the final PASS.
   Then refresh performance analytics:

   ```bash
   py scripts/performance_analytics.py --print
   ```
4. When watchdog PASSes, report: what changed, files touched, how it was verified, anything the
   human must do. Never submit anything from the dev track (submission is the product track's approval-gated flow);
   never touch protected paths.
