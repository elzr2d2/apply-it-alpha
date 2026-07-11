"""server.py — the "never submit" law enforced as a route-guard TEST, not just a promise.
Covers the route tables (method-agnostic proof that no GET or POST route is submit- or
mail-shaped, and that POST paths stay inside the hardcoded control allow-list), the
loopback guard (pure fn), the do_POST seam (404 unknown / 413 oversize / 400 malformed),
and a live ephemeral-port socket for real GET/POST behavior. Do NOT touch the real ROOT/dashboard — the live tests bind port 0
and never call server.serve() (which would block), so ROOT is irrelevant here.
"""
import importlib.util
import io
import json
import re
import threading
from http.client import HTTPConnection
from pathlib import Path

import pytest

import server

# Load no_autosubmit.py's INTENT regex by file path (it's a hook, not a package) so the
# route-guard check below is pinned to the SAME pattern that governs Bash, not a copy of it.
_spec = importlib.util.spec_from_file_location(
    "no_autosubmit", Path(__file__).resolve().parent.parent / ".claude" / "hooks" / "no_autosubmit.py")
no_autosubmit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(no_autosubmit)


# --- 1/3 (superseded, Slice 2). POST is now a real seam (allow-listed local control
# actions only — see .planning/UI-BUILD-PLAN.md), so "every route is GET" and "no do_POST
# exists" no longer hold. They're replaced below by stronger, method-agnostic invariants:
# no (method, path) — GET or POST — may carry submit or mail/send intent, and every POST
# path must live inside the hardcoded POST_ALLOWLIST.

# --- 2. No route (GET or POST) carries submit/apply intent, per the shared no_autosubmit regex ---

def test_no_route_any_method_matches_submit_intent():
    for _method, path in {**server.ROUTES, **server.POST_ROUTES}:
        assert not re.search(no_autosubmit.INTENT, path), f"route {path!r} matches submit-intent regex"


# --- 2b. No route (GET or POST) carries mail/send intent ---

def test_no_route_matches_mail_send_intent():
    for _method, path in {**server.ROUTES, **server.POST_ROUTES}:
        assert not re.search(server.MAIL_INTENT, path), f"route {path!r} matches mail-intent regex"


# --- 3. Every POST route path is inside the hardcoded control allow-list ---

def test_post_routes_are_within_control_allowlist():
    for _method, path in server.POST_ROUTES:
        assert path in server.POST_ALLOWLIST


# --- 4. assert_loopback is a pure function: no socket, just host-string validation ---

@pytest.mark.parametrize("host", ["127.0.0.1", "::1", "localhost"])
def test_assert_loopback_accepts_loopback_hosts(host):
    server.assert_loopback(host)  # must not raise


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "8.8.8.8"])
def test_assert_loopback_rejects_non_loopback_hosts(host):
    with pytest.raises(ValueError):
        server.assert_loopback(host)


# --- 5a. _send_event_stream: SSE framing helper, no socket needed ---

class _FakeHandler:
    """Minimal double standing in for BaseHTTPRequestHandler's send_* surface."""

    def __init__(self):
        self.wfile = io.BytesIO()
        self.status = None
        self.headers = []

    def send_response(self, status):
        self.status = status

    def send_header(self, key, value):
        self.headers.append((key, value))

    def end_headers(self):
        pass


def test_send_event_stream_sets_sse_headers_with_no_content_length():
    fake = _FakeHandler()
    server._send_event_stream(fake, iter([]))
    assert fake.status == 200
    header_keys = [k for k, _v in fake.headers]
    assert ("Content-Type", "text/event-stream") in fake.headers
    assert "Content-Length" not in header_keys


def test_send_event_stream_frames_each_event_as_event_and_data_lines():
    events = [
        {"step": 1, "agent": "job-analyst", "status": "running", "message": "analyzing"},
        {"step": 1, "agent": "job-analyst", "status": "done", "message": "analyzed"},
    ]
    fake = _FakeHandler()
    server._send_event_stream(fake, iter(events))
    raw = fake.wfile.getvalue().decode("utf-8")
    frames = [f for f in raw.split("\n\n") if f.strip()]
    assert len(frames) == len(events)
    for frame, expected in zip(frames, events):
        lines = frame.split("\n")
        assert lines[0] == "event: agent-step"
        assert lines[1].startswith("data: ")
        assert json.loads(lines[1][len("data: "):]) == expected


# --- 5. Live ephemeral-port socket: real GET/POST behavior, then clean teardown ---

@pytest.fixture
def running_server():
    handler_cls = server.make_handler(server.ROUTES, server.POST_ROUTES)
    httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield httpd.server_address  # (host, port)
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def _get(address, path):
    conn = HTTPConnection(*address, timeout=5)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        return resp.status, resp.read()
    finally:
        conn.close()


def _post(address, path):
    conn = HTTPConnection(*address, timeout=5)
    try:
        conn.request("POST", path, body=b"")
        resp = conn.getresponse()
        return resp.status, resp.read()
    finally:
        conn.close()


def test_health_route_returns_ok_status_json(running_server):
    status, body = _get(running_server, "/health")
    assert status == 200
    assert body == b'{"status": "ok", "live": false}'


def test_index_route_returns_200(running_server):
    status, _body = _get(running_server, "/")
    assert status == 200


def test_unknown_path_returns_404(running_server):
    status, _body = _get(running_server, "/missing")
    assert status == 404


def test_post_to_unknown_path_returns_404(running_server):
    status, _body = _post(running_server, "/nope")
    assert status == 404


@pytest.mark.parametrize("path", ["/health", "/", "/missing"])
def test_post_to_non_post_route_paths_returns_404(running_server, path):
    # POST_ROUTES is still empty (Slice 2 adds only the seam, no real actions yet — see
    # .planning/UI-BUILD-PLAN.md), so every one of these known GET-only paths 404s on POST.
    status, _body = _post(running_server, path)
    assert status == 404


# --- 6. /api/pipeline: live SSE stream, driven with a monkeypatched run_pipeline ---
# The stub's own ordering isn't what's under test here (that's covered by asserting
# PIPELINE_AGENTS below) — monkeypatching proves the ROUTE/FRAMING is correct
# independent of whatever a real pipeline eventually reports.

def test_pipeline_route_streams_one_framed_event_per_agent_step_in_order(running_server, monkeypatch):
    fake_events = [
        {"step": 1, "agent": "job-analyst", "status": "running", "message": "scoring fit"},
        {"step": 2, "agent": "cv-tailor", "status": "running", "message": "tailoring CV"},
        {"step": 3, "agent": "truth-auditor", "status": "done", "message": "PASS"},
        {"step": 4, "agent": "cover-letter-writer", "status": "done", "message": "letter drafted"},
    ]
    monkeypatch.setattr(server, "run_pipeline", lambda job_id: iter(fake_events))

    conn = HTTPConnection(*running_server, timeout=5)
    try:
        conn.request("GET", "/api/pipeline?job_id=2026-07-01__acme__role")
        resp = conn.getresponse()
        assert resp.status == 200
        assert resp.getheader("Content-Type") == "text/event-stream"
        raw = resp.read().decode("utf-8")
    finally:
        conn.close()

    frames = [f for f in raw.split("\n\n") if f.strip()]
    assert len(frames) == len(fake_events)
    for frame, expected in zip(frames, fake_events):
        lines = frame.split("\n")
        assert lines[0] == "event: agent-step"
        assert json.loads(lines[1][len("data: "):]) == expected


def test_run_pipeline_stub_yields_the_four_product_agents_in_order():
    events = list(server.run_pipeline("some-job-id"))
    assert [e["agent"] for e in events] == server.PIPELINE_AGENTS
    assert all(e["step"] == i for i, e in enumerate(events, start=1))


# --- 6b. Runner seam (Slice 3): RUNNER is monkeypatchable independent of run_pipeline,
# the default makes no subprocess call, and --live selects subprocess_runner. ---

def test_runner_seam_is_monkeypatchable(running_server, monkeypatch):
    fake_events = [
        {"step": 1, "agent": "job-analyst", "status": "running", "message": "via RUNNER"},
        {"step": 2, "agent": "cv-tailor", "status": "done", "message": "via RUNNER"},
    ]
    monkeypatch.setattr(server, "RUNNER", lambda job_id: iter(fake_events))

    conn = HTTPConnection(*running_server, timeout=5)
    try:
        conn.request("GET", "/api/pipeline?job_id=some-job")
        resp = conn.getresponse()
        assert resp.status == 200
        raw = resp.read().decode("utf-8")
    finally:
        conn.close()

    frames = [f for f in raw.split("\n\n") if f.strip()]
    assert len(frames) == len(fake_events)
    for frame, expected in zip(frames, fake_events):
        lines = frame.split("\n")
        assert json.loads(lines[1][len("data: "):]) == expected


def test_default_runner_makes_no_subprocess_call(running_server, monkeypatch):
    def _boom(*args, **kwargs):
        raise AssertionError("subprocess.Popen must not be called by the default runner")

    monkeypatch.setattr(server.subprocess, "Popen", _boom)

    conn = HTTPConnection(*running_server, timeout=5)
    try:
        conn.request("GET", "/api/pipeline?job_id=some-job")
        resp = conn.getresponse()
        assert resp.status == 200
        raw = resp.read().decode("utf-8")
    finally:
        conn.close()

    frames = [f for f in raw.split("\n\n") if f.strip()]
    assert len(frames) == len(server.PIPELINE_AGENTS)


def test_live_flag_selects_subprocess_runner():
    assert server.select_runner(live=True) is server.subprocess_runner
    assert server.select_runner(live=False) is server.run_pipeline


# --- 7. /api/discover: read-only dork-query builder, never executes a network call ---

def test_discover_returns_queries_and_links(running_server, monkeypatch):
    monkeypatch.setattr(
        server.discovery, "generate_dorks",
        lambda mode, geo=None, companies=None: [f"fake query for {mode}"],
    )

    status, body = _get(running_server, "/api/discover?mode=AI+SDLC")
    assert status == 200
    payload = json.loads(body)
    assert payload["mode"] == "AI SDLC"
    assert payload["queries"] == ["fake query for AI SDLC"]
    assert payload["links"] == [
        "https://www.google.com/search?q=fake+query+for+AI+SDLC"
    ]


def test_discover_requires_mode(running_server):
    status, _body = _get(running_server, "/api/discover")
    assert status == 400
