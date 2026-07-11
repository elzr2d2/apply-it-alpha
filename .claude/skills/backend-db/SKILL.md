---
name: backend-db
description: Use when reading or writing data/jobs.json or a job's meta.json, or persisting any tracker state.
---

# Backend & data

## Tracker integrity (the invariant)
- Source of truth: `data/jobs.json`. It **mirrors** each `jobs/<id>/meta.json` — every write must
  update **both**, keyed by `id`. `status.py` does exactly this (updates meta then the tracker row);
  `add_job.py` upserts the tracker by `id`. Never let the two drift.
- The dashboard rebuilds from `data/jobs.json` via a PostToolUse hook on any tracker/meta write;
  force it with `python scripts/build_dashboard.py`.

## Schema
- `scripts/model.py` is the pydantic `Job` schema (`id, company, role, status, status_history,
  match_score, decision, next_action…`). It documents the shape and validates it. The scripts
  currently work without invoking it — use it to validate before persisting when you touch job data.
- `status` must be one of the ten values in `STATUSES`; reject anything else (status.py already does).

## Writes: harden them
The scripts today do a plain `path.write_text(json.dumps(…, indent=2))` — a crash mid-write can
corrupt the tracker. When touching this code, prefer an **atomic write**: write a temp file in the
same dir, then `os.replace()` onto the target. Keep `indent=2` (diff-friendly).

## Portable notes (for reuse in other repos)
The pydantic model is the portable core. To back it with a real DB: **MongoDB** — one document per
job keyed by `id` (the JSON maps 1:1); **MSSQL** — a `jobs` table plus a `status_history` child
table. Keep money columns `DECIMAL`, never float/real. Validate through the pydantic model at the
edge regardless of store.
