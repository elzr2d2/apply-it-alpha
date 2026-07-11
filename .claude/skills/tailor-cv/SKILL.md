---
name: tailor-cv
description: Use when adapting, tailoring, or rewording a CV/resume for a specific job, or when checking a tailored CV clause for unsupported claims before it is treated as final.
---

# CV tailoring rules

**TRUTHFULNESS LAW:** use ONLY facts present in `profile/cv_master.md`. Invent nothing —
no skills, tools, employers, dates, or metrics that aren't already there. You may reorder,
reword, and select. You may not fabricate.

## Claim-fidelity contract

Every clause in the tailored CV must trace to one specific master line, and its **scope** may not
exceed that line's scope. Before finalizing, for each edited or added clause:

1. Name the master line number it comes from.
2. Check every noun/qualifier/tool/language in the clause against that line — if a word isn't in
   the master line and isn't a pure synonym of a word that is, cut it.
3. Check scope, not just words: if the clause binds a term (e.g. "lead", "built") to a *list* of
   items, every item in that list must already be inside that term's scope on the master line. A
   summary sentence combining two true facts into one clause can silently broaden either one —
   verify the combined clause, not just its parts.
4. If a JD keyword doesn't already appear verbatim or as a clear synonym in the master, it does not
   go in the CV, no matter how well it would match.

This applies equally to every rendered twin of the same CV (e.g. an ATS-safe submit copy) — a twin
that isn't regenerated from the audited source is itself a truth-fidelity gap.

## Rationalization table (real recorded failures — do not repeat)

| Rationalization | Why it fails | Real example |
|---|---|---|
| "The JD asks for Python and the candidate does use Python elsewhere, so it's basically true" | Master ties the tool to a *different* claim; splicing it onto this clause implies a fact the master never states for that clause | Added "in Python" to a GenAI/agentic-workflow summary sentence; master line 10 specifies no language for that work — Python only appears tied to QA/test frameworks |
| "One summary sentence combining two true bullets is still just a reword" | Combining can broaden scope even when each source bullet is individually true | "technical lead across these workflows" bound leadership to a list that included code review; master line 46's lead scope excludes code review |
| "This vendor/technique is adjacent to what's listed, close enough for ATS" | Adjacency is not presence; the truthfulness law has no adjacency exception | Draft included unsupported "LLM-based" and "AWS" wording not present in master — cut on audit |
| "I already fixed the main file, the twin/export copy can stay as-is" | An unregenerated twin re-introduces the exact claims the audit just removed | A per-employer twin CV file was not regenerated after `cv_tailored.md` fix — kept stale ordering and a bullet the audited version had cut |

## Red flags — stop and re-trace to the master line

- A clause reads well and matches the JD suspiciously exactly.
- A summary sentence merges two bullets into one.
- Any qualifier (language, tool, vendor, scale, team size) that isn't in the specific line you're citing.
- A rendered twin/export file you haven't diffed against the just-audited source.

## Formatting guidance
- Lead with the experience/skills the JD's hard requirements ask for (only if genuinely present).
- Mirror the JD's real keywords the candidate actually matches (ATS).
- Plain headings; no tables/graphics that break ATS parsers.
- Contact line must be plain readable text, not Markdown links — copy the candidate's own details
  verbatim from the master CV header in this shape:
  `<phone> | <email> | linkedin.com/in/<handle> | github.com/<handle>`.
- Cut weakly-relevant items rather than padding.
- Target a one-page application CV by default. Compress older roles and low-signal bullets before
  spilling to page 2.
- Use the candidate's reference résumé PDF in `profile/` as the presentation and diction baseline unless the human asks
  for a different template: uppercase section labels (`PROFESSIONAL SUMMARY`, `CORE SKILLS`,
  `SIGNATURE AI WORK`, `PROFESSIONAL EXPERIENCE`), the same concise master-CV phrasing, and the same
  teal-accented compact one-page feel.
- End the audit file with `## Changes`: list edits made and confirm every claim traces to the master
  CV. Do not submit/render the audit section; create a separate application-ready CV markdown without
  `## Changes` for `.docx`/`.pdf` output.
- A restrained role-appropriate color accent is acceptable in rendered headings, but key content must
  remain real text in a single ATS-safe column.
