"""Pipeline orchestration (ADR-0006 §6, Stage 4).

Invariant 6: AI calls are backend-only. The POC default is a DETERMINISTIC MOCK runner so the
demo is fast, free, and reproducible — it never calls a model. A `--live` seam mirrors
`scripts/server.py:subprocess_runner`, shelling `claude -p` to run the real /apply agents; opt-in
only, never the default, never exercised by tests. A third `api` mode (A4) reaches a real
Anthropic call through `services.ai.complete` for the two generation stages (cv-tailor,
cover-letter-writer) — also opt-in only, never the default, never exercised by tests except
through a monkeypatched fake (see `tests/test_pipeline_api.py`).

The mock adjustment transform is the truthfulness law in code: it only SELECTS and REORDERS lines
that already exist in the baseline artifact. A revision is audited PASS only if its content lines
are a subset (multiset) of the baseline's — so the mock can never fabricate a claim into a draft.
The `api` mode enforces the same law through a prompt instruction plus an independent
truth-audit re-check (`truth_audit.verdict_for_current_mode`) rather than a structural transform,
because a real model's output isn't structurally constrained the way the mock's reorder-only
transform is.
"""
from __future__ import annotations

import os
import subprocess
import threading
from typing import Iterator

from . import ai, evidence_pack, scoring, store, truth_audit, usage_telemetry

STAGES = ["job-analyst", "cv-tailor", "truth-auditor", "cover-letter-writer"]

# Stage-name aliases the frontend/CLI may send, shared by both the mock and api branches so the
# same stage string always maps to the same artifact kind regardless of AI_MODE.
_CV_STAGES = ("cv", "cv-tailor", "tailor")
_LETTER_STAGES = ("letter", "cover-letter-writer")
_AUDIT_STAGES = ("audit", "truth-auditor")

# MODE is one of config.AI_MODES ("mock" | "api" | "cli"). LIVE is kept for back-compat (older
# code/tests read/set it directly) and is always derived from MODE: LIVE = (MODE != "mock").
# Default is mock so both stay off at import time; never flipped during tests (conftest pins
# LIVE = False explicitly).
MODE = "mock"
LIVE = False


def set_mode(mode: str) -> None:
    """Set the pipeline's AI mode and derive LIVE from it.

    "mock" -> LIVE False (deterministic, free). "cli" -> LIVE True, dispatches to `_live_run`
    (shells the Claude Code CLI — unchanged, costed, opt-in). "api" -> LIVE True, dispatches to
    `_api_run`, which calls the real Anthropic API through `services.ai.complete` for the
    cv-tailor/cover-letter-writer generation stages (A4) — costed, opt-in, never the default.
    """
    global MODE, LIVE
    if mode not in ("mock", "api", "cli"):
        raise ValueError(f"Unknown pipeline mode={mode!r}; expected mock|api|cli")
    MODE = mode
    LIVE = mode != "mock"


def _content_lines(md: str) -> list[str]:
    return [ln.strip() for ln in (md or "").splitlines() if ln.strip()]


def audit_reorder(baseline_md: str, new_md: str) -> str:
    """PASS iff every content line of the new draft already exists in the baseline (pure
    select/reorder/subset — no new facts). Otherwise FAIL. This is the mock's truth gate."""
    base = {}
    for ln in _content_lines(baseline_md):
        base[ln] = base.get(ln, 0) + 1
    for ln in _content_lines(new_md):
        if base.get(ln, 0) <= 0:
            return "FAIL"
        base[ln] -= 1
    return "PASS"


def propose_adjustment(current_md: str, message: str) -> tuple[str, str]:
    """Produce a proposed revision by REORDERING bullet lines so those matching the request's
    keywords surface first within each contiguous bullet block. Returns (new_md, note).

    Selection + reordering only — never adds or invents content, so audit_reorder stays PASS.
    """
    keywords = [w for w in scoring._terms(message)]
    if not keywords:
        return current_md, "No actionable keywords found; draft unchanged."

    lines = current_md.splitlines()
    out: list[str] = []
    block: list[str] = []
    moved = 0

    def flush() -> None:
        nonlocal moved
        if not block:
            return
        matched = [ln for ln in block if any(k in ln.lower() for k in keywords)]
        rest = [ln for ln in block if ln not in matched]
        if matched and rest and matched != block[:len(matched)]:
            moved += len(matched)
        out.extend(matched + rest)
        block.clear()

    for ln in lines:
        if ln.lstrip().startswith(("-", "*")):
            block.append(ln)
        else:
            flush()
            out.append(ln)
    flush()

    new_md = "\n".join(out)
    if moved:
        note = f"Reordered {moved} bullet(s) to emphasise: {', '.join(keywords[:5])}."
    else:
        note = f"No bullets matched {', '.join(keywords[:5])}; draft unchanged."
    return new_md, note


def run_stage_events(conn, job_id: str, stage: str) -> Iterator[dict]:
    """SSE event stream for running one pipeline stage against a job.

    Dispatches on `MODE`: "cli" shells the real Claude Code CLI (`_live_run`); "api" calls the
    real Anthropic API for generation stages (`_api_run`, A4); otherwise (the default, "mock")
    seeds baseline revisions from existing artifacts and narrates — never fabricates an artifact.
    Yields {step, agent, status, message} dicts (same shape as server.py).
    """
    if MODE == "cli":
        yield from _live_run(job_id, stage)
        return
    if MODE == "api":
        yield from _api_run(conn, job_id, stage)
        return

    job = store.get_job(conn, job_id) or {}
    if stage in _CV_STAGES:
        rev = store.ensure_baseline_revision(conn, job_id, "cv")
        msg = ("seeded CV revision from artifact" if rev else "no cv_tailored.md on disk")
        yield {"step": 1, "agent": "cv-tailor", "status": "done", "message": f"[mock] {msg}"}
    elif stage in _AUDIT_STAGES:
        verdict = job.get("truth_audit") or "pending"
        yield {"step": 1, "agent": "truth-auditor", "status": "done",
               "message": f"[mock] truth audit verdict: {verdict}"}
    elif stage in _LETTER_STAGES:
        rev = store.ensure_baseline_revision(conn, job_id, "cover_letter")
        msg = ("seeded cover-letter revision" if rev else "no cover_letter.md on disk")
        yield {"step": 1, "agent": "cover-letter-writer", "status": "done", "message": f"[mock] {msg}"}
    else:  # analyze / full
        for i, agent in enumerate(STAGES, start=1):
            yield {"step": i, "agent": agent, "status": "done",
                   "message": f"[mock] {agent} would run for {job_id}"}


# --------------------------------------------------------------------------- api mode (A4)

# A full tailored CV / cover letter needs far more headroom than ai.DEFAULT_MAX_TOKENS (1024):
# the S4 live run produced drafts truncated mid-sentence at that limit. ai.complete raises
# AiError on stop_reason=max_tokens, so this cap is a hard fail bound, not a silent trim.
GENERATION_MAX_TOKENS = 4096

_GENERATION_SYSTEM = (
    "You are a careful CV/cover-letter drafting assistant bound by a strict truthfulness law: "
    "you may only select, reorder, and reword facts already present in the EVIDENCE PACK given "
    "below. Never invent, imply, or exaggerate a skill, tool, employer, date, metric, "
    "title, or seniority level that is not already present in the EVIDENCE PACK."
)


def _build_generation_prompt(kind: str, evidence_md: str, jd_md: str, analysis_md: str | None) -> str:
    """Build the generation prompt. The truthfulness law is stated twice (system + here) because
    this is the one seam where a real model, not a structural transform, produces draft content.

    `evidence_md` is the RENDERED evidence pack (`evidence_pack.render_pack`) -- a preselected
    subset of the master CV's content lines salient to `jd_md` -- never the raw full master CV.
    The independent truth-audit re-check that follows generation still receives the full master
    CV; only this drafting prompt is shrunk.
    """
    label = "tailored CV" if kind == "cv" else "cover letter"
    parts = [
        f"Draft a {label} for the job described below, in Markdown.",
        f"EVIDENCE PACK (the ONLY facts you may use -- reword these lines, invent nothing):\n{evidence_md}",
        f"JOB DESCRIPTION:\n{jd_md or '(none provided)'}",
    ]
    if analysis_md:
        parts.append(f"ANALYSIS (context only -- not a source of new facts):\n{analysis_md}")
    parts.append(
        f"Write the {label} now. Select, reorder, and reword ONLY facts already present in the "
        "EVIDENCE PACK above; invent nothing."
    )
    return "\n\n".join(parts)


def _strip_md_fence(text: str) -> str:
    """Unwrap a draft the model wrapped in one whole-document code fence (```markdown ... ```).

    The S4 live run showed sonnet sometimes fences the entire CV; left in place, the fence lines
    would flow into the applied artifact and the docx/pdf render as literal text. Only a single
    outermost fence is removed -- fences INSIDE a draft (legitimate content) are untouched.
    """
    lines = text.strip().splitlines()
    if len(lines) >= 2 and lines[0].startswith("```") and lines[-1].strip() == "```":
        return "\n".join(lines[1:-1]).strip() + "\n"
    return text


def _api_generate_stage(conn, job_id: str, kind: str, agent: str, step: int = 1) -> Iterator[dict]:
    """Generate one proposed revision (`kind` in {"cv", "cover_letter"}) via a real Anthropic call.

    Stores the result with `store.add_revision(..., origin="pipeline")`, which always inserts
    `applied=0`. NEVER writes to disk (`store.write_artifact` is not called here) and NEVER marks
    anything applied — only a human Apply (`routers/revisions.py:apply_revision`) can do that.

    Truth-audit baseline: the MASTER CV, not rev_no 1. This is a brand-new proposed draft — there
    is no prior tailored artifact to diff against yet. Contrast with `/adjust` (`routers/chat.py`),
    which edits an EXISTING tailored draft and therefore audits against rev_no 1; that baseline
    choice stays correct there because it's editing, not first-generating. Using the master CV
    here is the correct ground truth for a first-draft generation.

    On any `ai.AiError` (missing key, refusal, ...) this yields a `failed` event and returns
    without storing a revision — a failed generation must never leave a passing artifact behind.

    `step` distinguishes this stage's SSE frames when several generation stages run in one
    request (the api-mode `full` chain); single-stage runs keep the default 1.
    """
    yield {"step": step, "agent": agent, "status": "running",
           "message": f"[api] drafting {kind} via services.ai.complete"}
    master = store.read_profile("cv_master") or ""
    jd = store.read_artifact(job_id, "jd") or ""
    analysis = store.read_artifact(job_id, "analysis")
    pack = evidence_pack.build_pack(master, jd, analysis)
    if pack.fallback:
        yield {"step": step, "agent": agent, "status": "running",
               "message": f"[api] evidence-pack fallback: zero JD overlap, full master inlined for {kind}"}
    evidence_md = evidence_pack.render_pack(pack)
    prompt = _build_generation_prompt(kind, evidence_md, jd, analysis)
    metrics: dict = {}
    try:
        draft = ai.complete(prompt, system=_GENERATION_SYSTEM,
                            max_tokens=GENERATION_MAX_TOKENS, usage_sink=metrics.update)
    except ai.AiError as exc:
        if metrics:  # e.g. truncation: the model DID respond and the tokens WERE spent
            usage_telemetry.record(kind, metrics, passed=None)
        yield {"step": step, "agent": agent, "status": "failed",
               "message": f"[api] {kind} generation failed: {exc}"}
        return
    if metrics:
        usage_telemetry.record(kind, metrics, passed=None)
    draft = _strip_md_fence(draft)
    # Independent re-audit (the same gate used by /adjust and the apply-gate) — the generating
    # model never self-certifies its own draft. Audits the exact post-strip text that is stored.
    verdict = truth_audit.verdict_for_current_mode(master, draft, kind)
    store.add_revision(conn, job_id, kind, draft, origin="pipeline", truth_audit=verdict)
    yield {"step": step, "agent": agent, "status": "done",
           "message": f"[api] proposed {kind} revision -- truth audit: {verdict}"}


def _api_audit_stage(conn, job_id: str) -> Iterator[dict]:
    """Report the latest PROPOSED cv revision's already-stored verdict.

    Never re-reads the disk artifact and never makes a fresh model call here: the verdict was
    already computed (and stored on the revision row) at generation/adjustment time.
    """
    revs = store.list_revisions(conn, job_id, "cv")
    verdict = revs[-1]["truth_audit"] if revs and revs[-1]["truth_audit"] else "pending"
    yield {"step": 1, "agent": "truth-auditor", "status": "done",
           "message": f"[api] latest proposed cv revision truth audit: {verdict}"}


def _api_run(conn, job_id: str, stage: str) -> Iterator[dict]:
    """Real api-mode dispatch (A4).

    Generation stages (cv-tailor, cover-letter-writer) call `services.ai.complete` behind a
    truthfulness-law prompt and store a PROPOSED revision only. `full` chains those same two
    generation stages (S4 catch #2: the UI's "Run pipeline" button sends `full`, so it must
    reach real generation) — identical propose-only semantics, nothing beyond what the two
    stages already do. The audit stage reports the latest proposed revision's stored verdict.
    analyze stays narration-only: it never generates or touches a cv/cover-letter artifact, so
    this branch cannot fabricate a CV claim outside the two generation stages above.
    """
    if stage in _CV_STAGES:
        yield from _api_generate_stage(conn, job_id, "cv", "cv-tailor")
    elif stage in _LETTER_STAGES:
        yield from _api_generate_stage(conn, job_id, "cover_letter", "cover-letter-writer")
    elif stage in _AUDIT_STAGES:
        yield from _api_audit_stage(conn, job_id)
    elif stage == "full":
        # Continue-on-failure: _api_generate_stage swallows AiError into its own `failed` frame,
        # so a tailor failure never blocks the letter stage from reporting its own outcome.
        yield from _api_generate_stage(conn, job_id, "cv", "cv-tailor", step=1)
        yield from _api_generate_stage(conn, job_id, "cover_letter", "cover-letter-writer", step=2)
    else:  # analyze -- narration only; no artifact created or modified
        for i, agent in enumerate(STAGES, start=1):
            yield {"step": i, "agent": agent, "status": "done",
                   "message": f"[api] {agent} narration for {job_id} "
                              "(drafting happens via the cv-tailor/cover-letter-writer stages)"}


# Hard wall-clock bound for a headless cli run. A detached worker has no TTY, so a child that
# waits for input would otherwise hang forever; the timeout kills it and surfaces a `failed`
# frame instead of a stuck request. Override via APPLYIT_LIVE_TIMEOUT_S.
_LIVE_TIMEOUT_S = float(os.environ.get("APPLYIT_LIVE_TIMEOUT_S", "600"))


def _live_run(job_id: str, stage: str) -> Iterator[dict]:
    """REAL runner: shells the Claude Code CLI headless. Mirrors server.py:subprocess_runner.
    Opt-in only. The child inherits the repo's PreToolUse hooks.

    stdin is DEVNULL: launched from a uvicorn worker the child inherits a non-TTY pipe and would
    block forever waiting on stdin (the S4 "hangs at starting…" symptom). DEVNULL gives an
    immediate EOF so `-p/--print` runs truly non-interactively. A threaded watchdog kills the
    process after `_LIVE_TIMEOUT_S` — `proc.wait(timeout=)` can't interrupt a blocked stdout read,
    so a Timer that calls `proc.kill()` is the only cross-platform hard bound."""
    prompt = (f"Run the /apply {stage} stage for jobs/{job_id}. Drafts only — never submit, "
              f"never send mail.")
    proc = subprocess.Popen(["claude", "-p", "--output-format", "text", prompt],
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)
    timed_out = threading.Event()

    def _kill_on_timeout() -> None:
        timed_out.set()
        proc.kill()

    timer = threading.Timer(_LIVE_TIMEOUT_S, _kill_on_timeout)
    timer.start()
    seen: set[str] = set()
    step = 0
    try:
        for line in proc.stdout:
            for agent in STAGES:
                if agent in line and agent not in seen:
                    seen.add(agent)
                    step += 1
                    yield {"step": step, "agent": agent, "status": "running", "message": line.strip()}
        proc.wait()
    finally:
        timer.cancel()

    if timed_out.is_set():
        yield {"step": step + 1, "agent": "pipeline", "status": "failed",
               "message": f"headless run for {job_id} timed out after {_LIVE_TIMEOUT_S:.0f}s"}
        return
    status = "done" if proc.returncode == 0 else "failed"
    yield {"step": step + 1, "agent": "pipeline", "status": status,
           "message": f"headless run for {job_id} exited {proc.returncode}"}
