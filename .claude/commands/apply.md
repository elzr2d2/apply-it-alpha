---
description: Run the full application pipeline for a job (analyze, tailor CV, audit, cover letter).
---

Run the application pipeline for this job: $ARGUMENTS
(Expected format: `Company | Role | URL`. If only a role and/or location is given — no company and
no JD — start at step 0, discovery.)

Follow the pipeline in CLAUDE.md:
0. **Discovery (default when there's no concrete company+JD).** Follow the **dorking** skill
   (operators, host/geo filters, freshness, curated sources, the never-scrape law). Do NOT guess a
   company or scaffold on a lead. Pick the positioning mode that fits the role (canonical modes in
   `scripts/discovery.py` `MODE_KEYWORDS`; default to AI-Engineer-first per `positioning-direction`
   memory), then run `py scripts/discovery.py --mode "<mode>" [--geo-term "<loc>" ...]` to print
   Google-dork queries.
   Run those queries (WebSearch) and present the resulting postings as **unverified leads** (see the
   `verify-job-postings-live` rule). apply-it never scrapes or reads JD text — I open a lead, confirm
   it's live, and paste the JD back. Only then continue to step 1. If a concrete company+JD/URL was
   given, skip step 0.
1. Scaffold with `scripts/add_job.py`, then save the job description into the job's `jd.txt`
   (ask me to paste it if it isn't already provided).
2. Delegate to the **job-analyst** subagent.
3. If the verdict is skip, stop and tell me why. Otherwise continue.
4. Delegate to **cv-tailor**, then **truth-auditor** (re-tailor if the audit fails). After each
   truth-auditor verdict, log one episode (a hook can't see a subagent verdict, so log it yourself):

   ```bash
   py scripts/episodes.py --stage tailor --signal truth-auditor {--pass|--fail} \
     --detail "<one-line reason from the audit>" \
     --input-ref jobs/<id>/cv_tailored.md --run-id <id>
   ```

   `--fail` on every FAIL (that is the record `reflector` learns from); `--pass` on the final PASS.
   Then refresh performance analytics:

   ```bash
   py scripts/performance_analytics.py --print
   ```
5. Delegate to **cover-letter-writer**.
6. Update `data/jobs.json`, then give me a short summary: match score, verdict, and the file
   paths to review.
