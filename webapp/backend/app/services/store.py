"""File <-> SQLite bridge (ADR-0006 §3).

The on-disk filesystem stays the source of truth: `<data_root>/data/jobs.json`,
`<data_root>/jobs/<id>/*`, `<data_root>/profile/*`. SQLite is an indexed cache + the home for
net-new state (revisions, diffs, chat, claims, intake filters). Every file write upserts the
mirror row; reads come from sqlite after a sync, falling back to the file.

The active data root defaults to `webapp/data/` (auto-created empty on boot, see
`main._bootstrap_data_root`); `demo/` is an opt-in alternate root (`--demo` / `APPLYIT_DATA_ROOT`,
see config). Status writes mutate whichever root is active — real PII only if APPLYIT_DATA_ROOT
is explicitly pointed at a real profile/data root (human sign-off required).
"""
from __future__ import annotations

import json
import re
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from .. import config
from ..models import STATUSES
from ..vendor.atomic_io import atomic_write_text, job_lock

# kind -> filename inside jobs/<id>/
ARTIFACT_FILES = {
    "cv": "cv_tailored.md",
    "cover_letter": "cover_letter.md",
    "personal_letter": "personal_letter.md",
    "analysis": "analysis.md",
    "jd": "jd.txt",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# --------------------------------------------------------------------------- files

def _read_jobs_file() -> list[dict]:
    path = config.jobs_json_path()
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return data["jobs"] if isinstance(data, dict) else data


def _write_jobs_file(jobs: list[dict]) -> None:
    atomic_write_text(config.jobs_json_path(), json.dumps(jobs, indent=2) + "\n")


def _meta_path(job_id: str) -> Path:
    return config.jobs_dir() / job_id / "meta.json"


def _read_meta(job_id: str) -> dict:
    p = _meta_path(job_id)
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def _write_meta(job_id: str, meta: dict) -> None:
    atomic_write_text(_meta_path(job_id), json.dumps(meta, indent=2) + "\n")


def _enrich(job: dict) -> dict:
    """Merge richer per-job meta.json fields (truth_audit, positioning, files) into the list row."""
    meta = _read_meta(job["id"])
    merged = {**meta, **{k: v for k, v in job.items() if v not in (None, "", [])}}
    # meta wins for the net-new/structured fields
    for k in ("truth_audit", "positioning_mode", "positioning_why", "files", "location"):
        if meta.get(k) not in (None, "", [], {}):
            merged[k] = meta[k]
    return merged


def artifact_path(job_id: str, kind: str) -> Optional[Path]:
    name = ARTIFACT_FILES.get(kind)
    if not name or "/" in job_id or "\\" in job_id or ".." in job_id:
        return None
    return config.jobs_dir() / job_id / name


def read_artifact(job_id: str, kind: str) -> Optional[str]:
    p = artifact_path(job_id, kind)
    if p and p.exists():
        return p.read_text(encoding="utf-8")
    return None


def artifact_exists(job_id: str, kind: str) -> bool:
    """Stat-only presence check — never reads the artifact body."""
    p = artifact_path(job_id, kind)
    return bool(p and p.exists())


def write_artifact(job_id: str, kind: str, content: str) -> None:
    p = artifact_path(job_id, kind)
    if p is None:
        raise ValueError(f"invalid job_id/kind: {job_id}/{kind}")
    with job_lock(job_id):
        atomic_write_text(p, content)


# --------------------------------------------------------------------------- sqlite mirror

_SYNC_SIG: tuple | None = None


def _sync_signature() -> tuple:
    """Cheap change signature for the file side of the mirror: (path, mtime_ns, size) of
    jobs.json plus every jobs/<id>/meta.json. Stat-only — no file contents are read."""
    sig: list[tuple] = []
    jp = config.jobs_json_path()
    if jp.exists():
        st = jp.stat()
        sig.append((str(jp), st.st_mtime_ns, st.st_size))
    jdir = config.jobs_dir()
    if jdir.exists():
        for meta in sorted(jdir.glob("*/meta.json")):
            st = meta.stat()
            sig.append((str(meta), st.st_mtime_ns, st.st_size))
    return tuple(sig)


def invalidate_sync_cache() -> None:
    """Force the next sync_jobs to do a full resync (tests / explicit refresh)."""
    global _SYNC_SIG
    _SYNC_SIG = None


def sync_jobs(conn: sqlite3.Connection) -> None:
    """Upsert every file job into the sqlite mirror. Idempotent.

    Gated on a stat signature of jobs.json + all meta.json files: when nothing on disk changed
    since the last sync AND the mirror is non-empty, the full read/upsert/commit pass is skipped,
    so reads stop rewriting every row. Paths are part of the signature, so switching data roots
    (each test gets a fresh copy) always invalidates."""
    global _SYNC_SIG
    sig = _sync_signature()
    if sig == _SYNC_SIG and conn.execute("SELECT 1 FROM job LIMIT 1").fetchone() is not None:
        return
    for job in _read_jobs_file():
        upsert_job(conn, _enrich(job))
    conn.commit()
    _SYNC_SIG = sig


def upsert_job(conn: sqlite3.Connection, job: dict) -> None:
    conn.execute(
        """
        INSERT INTO job (id, company, role, location, source, url, date_found,
            match_score, decision, status, positioning_mode, positioning_confidence,
            positioning_runner_up, positioning_why, next_action, next_action_date, notes,
            files_json, status_history_json, truth_audit, updated_at)
        VALUES (:id, :company, :role, :location, :source, :url, :date_found,
            :match_score, :decision, :status, :positioning_mode, :positioning_confidence,
            :positioning_runner_up, :positioning_why, :next_action, :next_action_date, :notes,
            :files_json, :status_history_json, :truth_audit, :updated_at)
        ON CONFLICT(id) DO UPDATE SET
            company=excluded.company, role=excluded.role, location=excluded.location,
            source=excluded.source, url=excluded.url, date_found=excluded.date_found,
            match_score=excluded.match_score, decision=excluded.decision, status=excluded.status,
            positioning_mode=excluded.positioning_mode,
            positioning_confidence=excluded.positioning_confidence,
            positioning_runner_up=excluded.positioning_runner_up,
            positioning_why=excluded.positioning_why, next_action=excluded.next_action,
            next_action_date=excluded.next_action_date, notes=excluded.notes,
            files_json=excluded.files_json, status_history_json=excluded.status_history_json,
            truth_audit=excluded.truth_audit, updated_at=excluded.updated_at
        """,
        {
            "id": job["id"],
            "company": job.get("company", ""),
            "role": job.get("role", ""),
            "location": job.get("location"),
            "source": job.get("source", ""),
            "url": job.get("url", ""),
            "date_found": job.get("date_found"),
            "match_score": job.get("match_score"),
            "decision": job.get("decision"),
            "status": job.get("status", "found"),
            "positioning_mode": job.get("positioning_mode"),
            "positioning_confidence": job.get("positioning_confidence"),
            "positioning_runner_up": job.get("positioning_runner_up"),
            "positioning_why": job.get("positioning_why"),
            "next_action": job.get("next_action", ""),
            "next_action_date": job.get("next_action_date"),
            "notes": job.get("notes", ""),
            "files_json": json.dumps(job.get("files", {})),
            "status_history_json": json.dumps(job.get("status_history", [])),
            "truth_audit": job.get("truth_audit"),
            "updated_at": _now(),
        },
    )


def list_jobs(conn: sqlite3.Connection) -> list[dict]:
    sync_jobs(conn)
    rows = conn.execute("SELECT * FROM job ORDER BY date_found DESC, id DESC").fetchall()
    return [dict(r) for r in rows]


def get_job(conn: sqlite3.Connection, job_id: str) -> Optional[dict]:
    sync_jobs(conn)
    row = conn.execute("SELECT * FROM job WHERE id = ?", (job_id,)).fetchone()
    return dict(row) if row else None


# --------------------------------------------------------------------------- status write

def update_status(conn: sqlite3.Connection, job_id: str, new_status: str,
                  next_action: str = "", next_date: Optional[str] = None) -> dict:
    """Human-attested status change → jobs.json + meta.json + sqlite mirror.

    Never triggered by an automated signal; called only from POST /api/jobs/{id}/status.
    """
    if new_status not in STATUSES:
        raise ValueError(f"unknown status {new_status!r}")
    with job_lock(job_id):
        jobs = _read_jobs_file()
        target = next((j for j in jobs if j["id"] == job_id), None)
        if target is None:
            raise FileNotFoundError(f"job {job_id} not in tracker")

        today = datetime.now(timezone.utc).date().isoformat()
        if target.get("status") != new_status:
            history = target.setdefault("status_history", [])
            history.append({"status": new_status, "date": today})
        target["status"] = new_status
        if next_action:
            target["next_action"] = next_action
        if next_date is not None:
            target["next_action_date"] = next_date

        # ADR-0008 §3: per-job files before the shared tracker, so an interruption leaves
        # the job at worst ahead of jobs.json, never missing its own record.
        meta = _read_meta(job_id)
        if meta:
            meta.update({k: target[k] for k in
                         ("status", "status_history", "next_action", "next_action_date")
                         if k in target})
            _write_meta(job_id, meta)
        _write_jobs_file(jobs)

        upsert_job(conn, _enrich(target))
        conn.commit()
    return target


# --------------------------------------------------------------------------- profile

def _profile_file(base: str, exts: tuple[str, ...]) -> Optional[Path]:
    """Resolve a profile file trying the real name then the `.example` demo fallback."""
    pdir = config.profile_dir()
    for candidate in (base, base.replace(".", ".example.", 1)):
        p = pdir / candidate
        if p.exists():
            return p
    return None


def read_profile(name: str) -> Optional[str]:
    mapping = {
        "preferences": "preferences.yaml",
        "cv_master": "cv_master.md",
        "voice": "cover_letter_voice.md",
    }
    fname = mapping.get(name)
    if not fname:
        return None
    p = _profile_file(fname, ())
    return p.read_text(encoding="utf-8") if p else None


def pending_master_path() -> Path:
    return config.profile_dir() / "cv_master.pending.md"


def stage_master(content: str) -> None:
    atomic_write_text(pending_master_path(), content)


def commit_master() -> dict:
    """Commit staged pending content to the master CV with a timestamped backup.

    Writes to the ACTIVE data root's profile (`webapp/data/profile/` by default, or `demo/` with
    `--demo`) — never the repo's real profile/cv_master.md unless APPLYIT_DATA_ROOT explicitly
    points there. Requires prior stage().
    """
    pending = pending_master_path()
    if not pending.exists():
        raise FileNotFoundError("no staged content; call stage first")
    # target the real master name; if only the .example exists, replace that.
    existing = _profile_file("cv_master.md", ())
    target = existing or (config.profile_dir() / "cv_master.md")
    if target.exists():
        backup = target.with_suffix(f".{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.bak.md")
        shutil.copy2(target, backup)
    else:
        backup = None
    shutil.move(str(pending), str(target))
    return {"ok": True, "written": str(target.name),
            "backup": backup.name if backup else None}


# --------------------------------------------------------------------------- revisions

def next_rev_no(conn: sqlite3.Connection, job_id: str, kind: str) -> int:
    row = conn.execute(
        "SELECT MAX(rev_no) AS m FROM revision WHERE job_id=? AND kind=?", (job_id, kind)
    ).fetchone()
    return (row["m"] or 0) + 1


def add_revision(conn: sqlite3.Connection, job_id: str, kind: str, content_md: str,
                 origin: str = "manual", truth_audit: Optional[str] = None) -> dict:
    """Collision-free rev_no allocation (ADR-0008 §6): allocation + insert happen inside a
    serialized write (per-job lock for this process, BEGIN IMMEDIATE across connections),
    UNIQUE(job_id, kind, rev_no) enforces the invariant, and a constraint collision retries
    once with a fresh number rather than overwriting."""
    with job_lock(job_id):
        for attempt in (0, 1):
            try:
                if not conn.in_transaction:
                    conn.execute("BEGIN IMMEDIATE")
                rev_no = next_rev_no(conn, job_id, kind)
                cur = conn.execute(
                    """INSERT INTO revision (job_id, kind, rev_no, content_md, created_at, origin, truth_audit, applied)
                       VALUES (?,?,?,?,?,?,?,0)""",
                    (job_id, kind, rev_no, content_md, _now(), origin, truth_audit),
                )
                conn.commit()
                break
            except sqlite3.IntegrityError:
                conn.rollback()
                if attempt == 1:
                    raise
    return dict(conn.execute("SELECT * FROM revision WHERE id=?", (cur.lastrowid,)).fetchone())


def list_revisions(conn: sqlite3.Connection, job_id: str, kind: str) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM revision WHERE job_id=? AND kind=? ORDER BY rev_no", (job_id, kind)
    ).fetchall()
    return [dict(r) for r in rows]


def get_revision(conn: sqlite3.Connection, rev_id: int) -> Optional[dict]:
    row = conn.execute("SELECT * FROM revision WHERE id=?", (rev_id,)).fetchone()
    return dict(row) if row else None


def get_revision_by_no(conn: sqlite3.Connection, job_id: str, kind: str, rev_no: int) -> Optional[dict]:
    row = conn.execute(
        "SELECT * FROM revision WHERE job_id=? AND kind=? AND rev_no=?", (job_id, kind, rev_no)
    ).fetchone()
    return dict(row) if row else None


def _add_master_baseline_revision(conn: sqlite3.Connection, job_id: str, content_md: str) -> None:
    """Insert an explicit rev_no 0 holding the master CV, so the default diff (rev0->latest)
    is a real master -> tailored comparison. rev_no 1 (the tailored draft) is never disturbed."""
    conn.execute(
        """INSERT INTO revision (job_id, kind, rev_no, content_md, created_at, origin, truth_audit, applied)
           VALUES (?,?,0,?,?,?,NULL,0)""",
        (job_id, "cv", content_md, _now(), "master"),
    )
    conn.commit()


def ensure_baseline_revision(conn: sqlite3.Connection, job_id: str, kind: str) -> Optional[dict]:
    """Seed rev 1 from the on-disk artifact if no revision exists yet (so diffs have a base).

    For kind == 'cv' also seed a rev_no 0 baseline holding the master CV (when available), so
    the default diff (no from/to) compares master -> tailored rather than tailored -> tailored.
    """
    existing = list_revisions(conn, job_id, kind)
    if existing:
        return existing[0]
    content = read_artifact(job_id, kind)
    if content is None:
        return None
    row = conn.execute("SELECT truth_audit FROM job WHERE id=?", (job_id,)).fetchone()
    audit = row["truth_audit"] if row else None
    tailored = add_revision(conn, job_id, kind, content, origin="pipeline", truth_audit=audit)
    if kind == "cv":
        master = read_profile("cv_master")
        if master:
            _add_master_baseline_revision(conn, job_id, master)
    return list_revisions(conn, job_id, kind)[0]


def mark_revision_applied(conn: sqlite3.Connection, rev_id: int) -> None:
    conn.execute("UPDATE revision SET applied=1 WHERE id=?", (rev_id,))
    conn.commit()


def set_truth_audit(conn: sqlite3.Connection, job_id: str, verdict: str) -> dict:
    """Promote a job-level truth_audit verdict (human-apply only; see
    routers/revisions.py:apply_revision). Never called by a pipeline run -- only a human Apply of
    a PASS revision establishes a render-eligible job-level PASS (invariant 5).

    meta.json is this field's source of truth (`_enrich` always prefers it over jobs.json), so
    this writes meta.json -- seeding one from the tracker row if the job has none yet -- and
    mirrors the change into sqlite, following `update_status`'s file-then-mirror idiom.
    """
    with job_lock(job_id):
        jobs = _read_jobs_file()
        target = next((j for j in jobs if j["id"] == job_id), None)
        if target is None:
            raise FileNotFoundError(f"job {job_id} not in tracker")

        meta = _read_meta(job_id) or dict(target)
        meta["truth_audit"] = verdict
        _write_meta(job_id, meta)

        upsert_job(conn, _enrich(target))
        conn.commit()
    return target


# --------------------------------------------------------------------------- chat

def add_chat(conn: sqlite3.Connection, scope: str, job_id: Optional[str], role: str,
             text: str, produced_rev: Optional[int] = None) -> None:
    conn.execute(
        "INSERT INTO chat_msg (scope, job_id, role, text, created_at, produced_rev) VALUES (?,?,?,?,?,?)",
        (scope, job_id, role, text, _now(), produced_rev),
    )
    conn.commit()


def list_chat(conn: sqlite3.Connection, scope: str, job_id: Optional[str]) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM chat_msg WHERE scope=? AND (job_id=? OR ? IS NULL) ORDER BY id",
        (scope, job_id, job_id),
    ).fetchall()
    return [dict(r) for r in rows]


# --------------------------------------------------------------------------- create job

def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s or "untitled"


def create_job(conn: sqlite3.Connection, company: str, role: str, url: str = "",
               source: str = "intake", jd_text: str = "",
               location: Optional[str] = None) -> dict:
    """Scaffold a new job under <data_root>/jobs/<id>/ (jd.txt + meta.json), append to jobs.json,
    and mirror into sqlite. No web/network call — JD text is human-pasted (invariant 7)."""
    today = datetime.now(timezone.utc).date().isoformat()
    job_id = f"{today}__{slugify(company)}__{slugify(role)}"
    meta = {
        "id": job_id, "company": company, "role": role, "location": location,
        "source": source, "url": url, "date_found": today,
        "match_score": None, "decision": None, "status": "found",
        "status_history": [{"status": "found", "date": today}],
        "next_action": "", "next_action_date": None, "notes": "",
        "files": {"jd": f"jobs/{job_id}/jd.txt"},
    }
    with job_lock(job_id):
        atomic_write_text(config.jobs_dir() / job_id / "jd.txt", jd_text or "")
        _write_meta(job_id, meta)

        jobs = _read_jobs_file()
        if not any(j["id"] == job_id for j in jobs):
            jobs.append(meta)
            _write_jobs_file(jobs)

        upsert_job(conn, _enrich(meta))
        conn.commit()
    return meta
