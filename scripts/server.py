#!/usr/bin/env python3
"""Local agent-server (P1 dashboard + P2 console/SSE): serves the dashboard,
/health, a streamed pipeline-progress endpoint, and a read-only job-discovery
query builder.

Stdlib only, no external deps. Loopback-only by construction: refuses to bind
any non-loopback host (see assert_loopback). POST is accepted, but ONLY for a
hardcoded allow-list of discrete local control actions (see POST_ALLOWLIST) —
unknown POST paths 404, oversized bodies 413, malformed JSON 400. There is,
and will never be, a submit or mail/send route (CLAUDE.md "never submit" /
"mail is human-only" laws) — see test_server.py's method-agnostic guard tests
for the structural proof. /api/pipeline streams agent-step events over SSE
(GET, so the browser's EventSource can consume it directly) — it produces
DRAFTS ONLY, exactly like the /apply slash command; there is no route that
submits anything anywhere.

Runner seam: /api/pipeline is served by whatever run_pipeline (the honest
stub, default) or RUNNER (an explicit override) resolves to at request time —
see _dispatch_pipeline. `serve(..., live=True)` / the CLI's `--live` flag
switch the runner to subprocess_runner, which shells the Claude Code CLI
headless to run the real product pipeline; this is opt-in only, never the
default, and never exercised by tests.
"""
import argparse, json, subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Iterator
from urllib.parse import parse_qs, quote_plus, urlsplit

import add_job
import build_dashboard
import discovery
import render
import set_master_cv
import status as status_cli

ROOT = Path(__file__).resolve().parent.parent

LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost"}

# Body-size cap for any POST request (defense against unbounded reads); a request whose
# Content-Length exceeds this gets 413 without the body being parsed.
MAX_POST_BODY = 1 * 1024 * 1024  # 1 MiB

# Shared submit-intent regex lives in the no_autosubmit hook (tests pin-import it so the
# route guard checks the SAME pattern that governs Bash, not a copy). This module also defines
# its own mail/send intent regex, since no_autosubmit's mail patterns are shell-command-shaped
# (e.g. "gmail...send", "messages().send") rather than URL-path-shaped.
MAIL_INTENT = r"(?:send|mail|gmail|smtp)"

# The ONLY paths ever permitted to appear as a POST route. Any POST_ROUTES entry outside this
# set is a bug, not a feature — enforced below (see _validate_post_routes) so a future slice
# can't silently widen the POST surface without touching this allow-list too.
POST_ALLOWLIST = {
    "/api/triage",
    "/api/render",
    "/api/cv-master/stage",
    "/api/cv-master/commit",
    "/api/status",
    "/api/add",
}

FALLBACK_HTML = (
    "<!doctype html><html><head><meta charset=\"utf-8\">"
    "<title>Job Command Center</title></head><body>"
    "<p>dashboard/index.html not found — run scripts/build_dashboard.py</p>"
    "</body></html>"
)

# The 4 product-pipeline agents, in run order (mirrors CLAUDE.md's /apply steps
# 2, 4, 5, 7 — analysis/tailor/audit/letter; review-loop steps are omitted from
# this stub, see run_pipeline docstring).
PIPELINE_AGENTS = ["job-analyst", "cv-tailor", "truth-auditor", "cover-letter-writer"]

# Explicit, introspectable route table: (method, path) -> handler name.
ROUTES = {
    ("GET", "/health"): "health",
    ("GET", "/"): "index",
    ("GET", "/api/pipeline"): "pipeline",
    ("GET", "/api/discover"): "discover",
}

# Discrete local control actions (Slices 4-5, .planning/UI-BUILD-PLAN.md's endpoint table).
# Every path here must already be in POST_ALLOWLIST (enforced by _validate_post_routes below).
POST_ROUTES: dict[tuple[str, str], str] = {
    ("POST", "/api/triage"): "triage",
    ("POST", "/api/render"): "render",
    ("POST", "/api/cv-master/stage"): "cv_master_stage",
    ("POST", "/api/cv-master/commit"): "cv_master_commit",
    ("POST", "/api/status"): "status",
    ("POST", "/api/add"): "add",
}

# meta.json field the truth-auditor agent's verdict is recorded under (see .claude/agents/
# truth-auditor.md). No existing script wrote this field before this slice; this IS the
# contract: any value other than PASS (including the field being absent entirely) means "not
# yet passed" — POST /api/render refuses with 409 rather than guessing.
TRUTH_AUDIT_FIELD = "truth_audit"
TRUTH_AUDIT_PASS = "PASS"

# Where POST /api/cv-master/stage parks validated-but-uncommitted content. Never the real
# profile/cv_master.md — only POST /api/cv-master/commit (via set_master_cv.replace_master)
# is allowed to touch that file.
PENDING_MASTER_REL = "profile/cv_master.pending.md"


def _validate_post_routes(post_routes: dict) -> None:
    """Raise ValueError if any POST route path falls outside POST_ALLOWLIST.

    Pure function, no I/O — called at module import (against POST_ROUTES) and again
    inside make_handler (against whatever post_routes it's given), so the allow-list is
    enforced regardless of which call site introduces a new route.
    """
    for _method, path in post_routes:
        if path not in POST_ALLOWLIST:
            raise ValueError(
                f"POST route {path!r} is outside POST_ALLOWLIST {sorted(POST_ALLOWLIST)}"
            )


_validate_post_routes(POST_ROUTES)


def run_pipeline(job_id: str) -> Iterator[dict]:
    """STUB pipeline runner — yields one {step, agent, status, message} dict per
    product agent, in order. This is an HONEST STUB: it calls NO real agent, no
    Claude Agent SDK, no subprocess — it does not touch jobs/<job_id>/* at all.
    This remains the default runner (see RUNNER / _dispatch_pipeline below);
    tests monkeypatch this function directly to prove the SSE framing/route is
    correct independent of what a real pipeline run would report.
    """
    for i, agent in enumerate(PIPELINE_AGENTS, start=1):
        yield {"step": i, "agent": agent, "status": "done",
               "message": f"[stub] {agent} would run here for {job_id}"}


def subprocess_runner(job_id: str) -> Iterator[dict]:
    """REAL pipeline runner: shells the Claude Code CLI headless (`claude -p
    ...`) with a prompt instructing it to run the /apply product pipeline
    stages (job-analyst, cv-tailor, truth-auditor, cover-letter-writer) for
    jobs/<job_id> — drafts only, never submit. The child process inherits this
    repo's PreToolUse hooks (guardrails.py, no_autosubmit.py, protect_master.py);
    those hooks are what actually stop it from writing protected paths or
    submitting/mailing anything, not this function.

    Parsing stdout into {step, agent, status, message} events is BEST-EFFORT,
    not a structured protocol: the CLI's output has no machine-readable
    schema, so this just watches each line for the first occurrence of a
    PIPELINE_AGENTS name and emits one "running" event per name seen, then a
    final "done"/"failed" event derived from the exit code. If the CLI's
    output format changes, events may under- or over-fire — that is an
    accepted limitation of a log-scrape, not a guarantee.

    Only reached via serve(..., live=True) / the `--live` CLI flag. NEVER
    called during tests or default serving — the default runner is the
    honest stub run_pipeline above.
    """
    prompt = (
        f"Run the /apply product pipeline stages (job-analyst, cv-tailor, "
        f"truth-auditor, cover-letter-writer) for jobs/{job_id}. "
        f"Drafts only — never submit, never send mail."
    )
    proc = subprocess.Popen(
        ["claude", "-p", prompt],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    seen = set()
    step = 0
    for line in proc.stdout:
        for agent in PIPELINE_AGENTS:
            if agent in line and agent not in seen:
                seen.add(agent)
                step += 1
                yield {"step": step, "agent": agent, "status": "running", "message": line.strip()}
    proc.wait()
    if proc.returncode == 0:
        yield {"step": step + 1, "agent": "pipeline", "status": "done",
               "message": f"headless run for {job_id} exited 0"}
    else:
        yield {"step": step + 1, "agent": "pipeline", "status": "failed",
               "message": f"headless run for {job_id} exited {proc.returncode}"}


# RUNNER is the pluggable seam for /api/pipeline: None means "use the current
# run_pipeline global" (see _dispatch_pipeline), so tests that monkeypatch
# run_pipeline directly keep working unchanged. Setting RUNNER explicitly
# (a test monkeypatching it, or serve(..., live=True) via select_runner)
# takes priority over run_pipeline.
RUNNER = None


def select_runner(live: bool):
    """Pick the pipeline runner for a given `live` flag: subprocess_runner
    (real, costed AI agent calls) when True, the honest stub run_pipeline
    otherwise. Factored out of serve() so the selection logic is testable
    without starting a real server or invoking a subprocess.
    """
    return subprocess_runner if live else run_pipeline


def _dispatch_pipeline(job_id: str) -> Iterator[dict]:
    """Resolve which runner serves this /api/pipeline request. Prefers RUNNER
    when it has been explicitly set (via serve(..., live=True)/--live, or a
    test monkeypatching server.RUNNER); otherwise falls back to the current
    run_pipeline global, so pre-existing tests that monkeypatch run_pipeline
    directly are unaffected by this seam.
    """
    runner = RUNNER if RUNNER is not None else run_pipeline
    return runner(job_id)


def _send_event_stream(handler, events) -> None:
    """Write `events` (an iterable of JSON-serializable dicts) as a
    text/event-stream response on `handler`. Each event becomes one SSE frame:
    an `event:` line, a `data:` line carrying the JSON payload, and a blank
    line, flushed immediately so the browser's EventSource sees it as it
    arrives (not buffered until the generator finishes). No Content-Length —
    SSE is an open, chunked stream.
    """
    handler.send_response(200)
    handler.send_header("Content-Type", "text/event-stream")
    handler.send_header("Cache-Control", "no-cache")
    handler.end_headers()
    for event in events:
        handler.wfile.write(b"event: agent-step\n")
        handler.wfile.write(f"data: {json.dumps(event)}\n\n".encode("utf-8"))
        handler.wfile.flush()


def _job_dir(job_id: str) -> Path | None:
    """Resolve job_id to jobs/<job_id> under ROOT, or None if job_id is empty, contains a path
    separator or '..', or (belt-and-suspenders) resolves outside ROOT/jobs. Used by POST
    /api/render so a crafted job_id can never read/write outside the jobs/ tree.
    """
    if not job_id or "/" in job_id or "\\" in job_id or ".." in job_id:
        return None
    jobs_root = (ROOT / "jobs").resolve()
    try:
        candidate = (jobs_root / job_id).resolve()
    except OSError:
        return None
    if not candidate.is_relative_to(jobs_root):
        return None
    return candidate


def assert_loopback(host: str) -> None:
    """Raise ValueError unless host is a loopback address/hostname.

    Pure function, no I/O — call before any socket is created.
    """
    if host not in LOOPBACK_HOSTS:
        raise ValueError(
            f"refusing to bind non-loopback host {host!r}; "
            f"only {sorted(LOOPBACK_HOSTS)} are allowed"
        )


def make_handler(routes: dict, post_routes: dict | None = None):
    """Build a BaseHTTPRequestHandler subclass dispatching GET on `routes` and
    POST on `post_routes` (default: no POST routes at all, i.e. every POST 404s).

    `post_routes` paths must be a subset of POST_ALLOWLIST — raises ValueError
    otherwise, so a new route can't be wired up without also widening the
    allow-list on purpose.
    """
    post_routes = post_routes or {}
    _validate_post_routes(post_routes)

    class Handler(BaseHTTPRequestHandler):
        def _send_json(self, status: int, payload: dict):
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_html(self, status: int, html: str):
            body = html.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_health(self):
            self._send_json(200, {"status": "ok", "live": RUNNER is subprocess_runner})

        def do_index(self):
            index = ROOT / "dashboard" / "index.html"
            try:
                self._send_html(200, build_dashboard.render_html(include_private=True))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                if index.exists():
                    self._send_html(200, index.read_text(encoding="utf-8"))
                else:
                    self._send_html(200, FALLBACK_HTML)

        def do_pipeline(self):
            query = parse_qs(urlsplit(self.path).query)
            job_id = query.get("job_id", ["unknown"])[0]
            _send_event_stream(self, _dispatch_pipeline(job_id))

        def do_discover(self):
            """Read-only dork-query builder: NEVER performs a network call. Returns the
            query strings discovery.generate_dorks assembles plus ready-to-click Google
            search links built with urllib.parse.quote_plus — the human runs them in
            their own browser (see discovery.py's module docstring)."""
            query = parse_qs(urlsplit(self.path).query)
            mode = query.get("mode", [None])[0]
            if not mode:
                self._send_json(400, {"error": "mode is required"})
                return
            geo_param = query.get("geo", [None])[0]
            geo = "Israel" if geo_param is None else (None if geo_param == "none" else geo_param)
            company = query.get("company", [None])[0]
            companies = [company] if company else None
            try:
                queries = discovery.generate_dorks(mode, geo, companies)
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            links = [f"https://www.google.com/search?q={quote_plus(q)}" for q in queries]
            self._send_json(200, {"mode": mode, "queries": queries, "links": links})

        def do_triage(self, payload):
            """Land a discovered lead at status=found via add_job.create_job — the exact same
            scaffold+tracker-upsert path the CLI (`py scripts/add_job.py`) uses, so hooks that
            key off that call path fire identically either way. NEVER performs any web/network
            call: it only writes jobs/<id>/{jd.txt,meta.json} and upserts data/jobs.json."""
            company = str(payload.get("company") or "").strip()
            role = str(payload.get("role") or "").strip()
            if not company or not role:
                self._send_json(400, {"error": "company and role are required"})
                return
            url = str(payload.get("url") or "")
            source = str(payload.get("source") or "")
            meta = add_job.create_job(company=company, role=role, url=url, source=source)
            self._send_json(200, {"job_id": meta["id"], "status": meta["status"]})

        def do_add(self, payload):
            """Land a directly-entered job at status=found via add_job.create_job — the chat
            dock's `/add` command. Same scaffold+tracker-upsert core as do_triage (same
            add_job.create_job call), but defaults source to "chat" to distinguish direct entry
            from a discovered lead. NEVER performs any web/network call: it only writes
            jobs/<id>/{jd.txt,meta.json} and upserts data/jobs.json."""
            company = str(payload.get("company") or "").strip()
            role = str(payload.get("role") or "").strip()
            if not company or not role:
                self._send_json(400, {"error": "company and role are required"})
                return
            url = str(payload.get("url") or "")
            source = str(payload.get("source") or "chat")
            meta = add_job.create_job(company=company, role=role, url=url, source=source)
            self._send_json(200, {"job_id": meta["id"], "status": meta["status"]})

        def do_render(self, payload):
            """Export jobs/<job_id>/cv_tailored.md to docx/pdf via render.render — refuses with
            409 unless meta.json records truth_audit == "PASS" (see TRUTH_AUDIT_FIELD)."""
            job_id = str(payload.get("job_id") or "")
            job_dir = _job_dir(job_id)
            if job_dir is None:
                self._send_json(400, {"error": "invalid job_id"})
                return
            meta_path = job_dir / "meta.json"
            cv_path = job_dir / "cv_tailored.md"
            if not meta_path.exists() or not cv_path.exists():
                self._send_json(404, {"error": "job or cv_tailored.md not found"})
                return
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                self._send_json(404, {"error": "job metadata is malformed"})
                return
            if meta.get(TRUTH_AUDIT_FIELD) != TRUTH_AUDIT_PASS:
                self._send_json(409, {"error": "truth audit not PASS"})
                return
            try:
                docx_path, pdf_path = render.render(cv_path)
            except (FileNotFoundError, ValueError) as exc:
                self._send_json(400, {"error": str(exc)})
                return
            self._send_json(200, {
                "docx": str(docx_path.relative_to(ROOT)),
                "pdf": str(pdf_path.relative_to(ROOT)),
            })

        def do_cv_master_stage(self, payload):
            """Validate uploaded CV content (render.parse_markdown) and write it ONLY to
            PENDING_MASTER_REL — never the real profile/cv_master.md. Committing that change
            requires a separate, explicit POST /api/cv-master/commit {confirmed: true}."""
            content = payload.get("content")
            if not isinstance(content, str) or not content.strip():
                self._send_json(400, {"error": "content is required"})
                return
            try:
                parsed = render.parse_markdown(content)
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            pending_path = ROOT / PENDING_MASTER_REL
            pending_path.parent.mkdir(parents=True, exist_ok=True)
            pending_path.write_text(content, encoding="utf-8")
            headings = [b.text for b in parsed.blocks if b.kind in ("h1", "h2")]
            self._send_json(200, {"ok": True, "headings": headings})

        def do_cv_master_commit(self, payload):
            """Commit a previously staged PENDING_MASTER_REL to the real master CV via
            set_master_cv.replace_master(confirmed=True) — refuses (400) unless the request
            body carries {"confirmed": true} AND a prior stage call left content pending."""
            if payload.get("confirmed") is not True:
                self._send_json(400, {"error": "confirmed must be true"})
                return
            pending_path = ROOT / PENDING_MASTER_REL
            if not pending_path.exists():
                self._send_json(400, {"error": "no staged content; call /api/cv-master/stage first"})
                return
            try:
                result = set_master_cv.replace_master(pending_path, confirmed=True)
            except (ValueError, FileNotFoundError) as exc:
                self._send_json(400, {"error": str(exc)})
                return
            pending_path.unlink()
            self._send_json(200, result)

        def do_status(self, payload):
            """Human-clicked status bump only (per UI-SPEC.md: never triggered by an automated
            Gmail read or any other autonomous signal) — calls status.update_status, the same
            path the CLI (`py scripts/status.py`) uses."""
            job_id = str(payload.get("job_id") or "")
            new_status = str(payload.get("status") or "")
            if not job_id or not new_status:
                self._send_json(400, {"error": "job_id and status are required"})
                return
            next_action = str(payload.get("next") or "")
            next_date = payload.get("date") or None
            try:
                meta = status_cli.update_status(job_id, new_status, next_action, next_date)
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            except FileNotFoundError as exc:
                self._send_json(404, {"error": str(exc)})
                return
            self._send_json(200, {"job_id": job_id, "status": meta["status"]})

        def do_GET(self):
            path = urlsplit(self.path).path  # strip any query string before lookup
            name = routes.get(("GET", path))
            if name is None:
                self._send_json(404, {"error": "not found", "path": self.path})
                return
            getattr(self, f"do_{name}")()

        def do_POST(self):
            path = urlsplit(self.path).path
            name = post_routes.get(("POST", path))

            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_POST_BODY:
                self.close_connection = True
                self._send_json(413, {"error": "payload too large", "max_bytes": MAX_POST_BODY})
                return
            raw = self.rfile.read(length) if length else b""

            if name is None:
                self._send_json(404, {"error": "not found", "path": self.path})
                return

            try:
                payload = json.loads(raw.decode("utf-8")) if raw else {}
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                self._send_json(400, {"error": "malformed JSON", "detail": str(exc)})
                return

            getattr(self, f"do_{name}")(payload)

        def log_message(self, fmt, *args):
            pass  # keep stdout quiet; not a logging concern for P1

    return Handler


def serve(host: str = "127.0.0.1", port: int = 8765, live: bool = False) -> None:
    """Start the loopback server. `live=False` (default) keeps /api/pipeline on
    the honest stub. `live=True` switches it to subprocess_runner, which
    shells the real Claude Code CLI and spends real, costed AI agent calls —
    only ever opt-in via this flag / the `--live` CLI arg, never the default.
    """
    assert_loopback(host)
    global RUNNER
    RUNNER = select_runner(live)
    if live:
        print("*** LIVE MODE: real, costed AI agent runs via the Claude Code CLI ***")
    handler_cls = make_handler(ROUTES, POST_ROUTES)
    httpd = ThreadingHTTPServer((host, port), handler_cls)
    print(f"apply-it server listening on http://{host}:{port} (loopback only)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="apply-it local dashboard server (P1 skeleton)")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument(
        "--live", action="store_true",
        help="use the real subprocess-backed pipeline runner (costed AI agent "
             "calls via the Claude Code CLI) instead of the honest stub",
    )
    args = ap.parse_args()
    serve(host=args.host, port=args.port, live=args.live)
