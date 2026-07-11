---
name: analyze-job
description: Use when screening or analysing a job description for fit, scoring a match, or deciding apply/maybe/skip.
---

# Job analysis rubric

Produce Markdown with these sections:

1. **Role summary** — title, seniority, stack, contract type, location, remote/onsite.
2. **Requirements** — hard requirements vs nice-to-haves, pulled from the JD.
3. **Match score (0-100)**, weighted by `profile/preferences.yaml`:
   - target_roles alignment (30)
   - core_skills overlap (30)
   - must_have satisfied (20)
   - nice_to_have bonus (10)
   - no dealbreakers + company reputation (10; subtract heavily for a dealbreaker; also scale on
     the Glassdoor rating — see Company reputation below)
4. **Company reputation (Glassdoor)** — capture what WebSearch returns for the company: overall
   rating (X.X/5) and review count, sub-ratings (work-life balance, culture, comp) and
   %-would-recommend when present, the role-specific rating if one exists, and 2–3 recurring
   pros/cons themes (quote briefly). State the source and that it's as-of today. If no Glassdoor
   rating is found, write "not found" — never invent a score, and score this bucket as if reputation
   were neutral (full marks, gated only by dealbreakers). How the rating feeds the 10-pt bucket:
   - ≥ 3.5, or not found → no reputation penalty.
   - 3.0–3.4 → minor drag (−2 to −3); note in Gaps / risks.
   - 2.5–2.9 → −5 to −7 and a prominent risk flag; verdict caps at MAYBE.
   - < 2.5 with corroborating toxic themes → treat as a dealbreaker → SKIP.
5. **Verdict** — APPLY (>=70), MAYBE (50-69), SKIP (<50, any dealbreaker, or a <2.5 toxic-theme
   Glassdoor rating). One-line reason.
6. **Emphasize** — strengths to foreground in the CV (only things actually in the CV).
7. **Gaps / risks** — missing skills, vague JD, dealbreaker flags, low Glassdoor rating.
8. **Positioning mode** — obtained from `scripts/positioning_cli.py` (never hand-picked); record
   mode, confidence, runner-up, and why in `analysis.md` and `meta.json`.

Be blunt and specific. Mostly-manual QA or short-term contract → SKIP regardless of score.
