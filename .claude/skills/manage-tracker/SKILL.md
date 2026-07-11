---
name: manage-tracker
description: Use when adding a job, changing an application status, or reviewing follow-ups that are due.
---

# Tracker management

- Source of truth: `data/jobs.json` (mirrors each `jobs/<id>/meta.json`).
- Add/scaffold a job: `python scripts/add_job.py --company "X" --role "Y" --url "Z"`.
- Change status: `python scripts/status.py <job-id> <new-status> [--next "text" --date YYYY-MM-DD]`.
- Valid statuses: found, to_apply, applied, waiting, hr_contacted, interview, offer,
  rejected, follow_up_needed, skipped.
- The dashboard auto-rebuilds via a hook on any tracker/meta write. Force it:
  `python scripts/build_dashboard.py`.
- Follow-ups due = jobs where `next_action_date <= today` and status in
  {applied, waiting, hr_contacted, follow_up_needed}.
