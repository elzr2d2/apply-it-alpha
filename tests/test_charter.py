"""tests/test_charter.py — the Slice 7 acceptance gate for .planning/UI-BUILD-PLAN.md /
.planning/UI-SPEC.md's "Charter invariants": consolidates every structural "never submit,
never mail, loopback-only" proof about the dashboard server and the built HTML into a single
file. These checks overlap on purpose with the per-unit tests in tests/test_server.py and
tests/test_set_master_cv.py (which stay authoritative for their own edge cases) — this file is
the one place a reviewer (or a future slice) can run to see the whole charter proved at once.

If any assertion here goes red: escalate, never relax the invariant.
"""
import importlib.util
import re
from pathlib import Path

import pytest

import build_dashboard
import server
import set_master_cv
from helpers import write_tracker

# Pin-import no_autosubmit.py's INTENT regex by file path (it's a hook, not a package) — mirrors
# tests/test_server.py, so this charter check is bound to the SAME pattern that governs Bash,
# not a copy of it.
_spec = importlib.util.spec_from_file_location(
    "no_autosubmit", Path(__file__).resolve().parent.parent / ".claude" / "hooks" / "no_autosubmit.py")
no_autosubmit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(no_autosubmit)


# --- (a) + (b): no route, of either method, is submit- or mail-shaped ---

def test_no_route_any_method_matches_submit_intent():
    for _method, path in {**server.ROUTES, **server.POST_ROUTES}:
        assert not re.search(no_autosubmit.INTENT, path), f"route {path!r} matches submit-intent regex"


def test_no_route_any_method_matches_mail_intent():
    for _method, path in {**server.ROUTES, **server.POST_ROUTES}:
        assert not re.search(server.MAIL_INTENT, path), f"route {path!r} matches mail-intent regex"


# --- (c): assert_loopback rejects non-loopback hosts ---

@pytest.mark.parametrize("host", ["0.0.0.0", "::", "8.8.8.8"])
def test_assert_loopback_rejects_non_loopback_hosts(host):
    with pytest.raises(ValueError):
        server.assert_loopback(host)


# --- (d): every POST route path is inside POST_ALLOWLIST, and the allow-list itself carries no
# submit/mail-shaped path (so a future slice can't launder a submit route through the allow-list) ---

def test_post_routes_are_subset_of_allowlist():
    post_paths = {path for _method, path in server.POST_ROUTES}
    assert post_paths <= server.POST_ALLOWLIST


def test_post_allowlist_itself_has_no_submit_or_mail_shaped_path():
    for path in server.POST_ALLOWLIST:
        assert not re.search(no_autosubmit.INTENT, path), f"allow-listed path {path!r} matches submit-intent regex"
        assert not re.search(server.MAIL_INTENT, path), f"allow-listed path {path!r} matches mail-intent regex"


# --- (e): set_master_cv.replace_master (and its CLI) refuse without --confirmed ---
# (full edge-case coverage lives in tests/test_set_master_cv.py; repeated here so the whole
# charter can be verified from this one file)

def test_replace_master_refuses_without_confirmed(sandbox, tmp_path):
    content = tmp_path / "new_cv.md"
    content.write_text("# Name\n\n## Summary\nSome truthful summary.\n", encoding="utf-8")

    with pytest.raises(ValueError):
        set_master_cv.replace_master(content, confirmed=False)

    assert not (sandbox / "profile" / "cv_master.md").exists()


def test_set_master_cv_cli_refuses_without_confirmed_flag(sandbox, tmp_path, monkeypatch, capsys):
    import sys

    content = tmp_path / "new_cv.md"
    content.write_text("# Name\n\n## Summary\nSome truthful summary.\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["set_master_cv.py", str(content)])

    rc = set_master_cv.main()

    assert rc != 0
    assert not (sandbox / "profile" / "cv_master.md").exists()
    assert "Refusing" in capsys.readouterr().err


# --- (f): the built dashboard HTML carries no submit/mail CONTROL ---
# Asserted on CONTROLS, not raw content substrings (e.g. "gmail.com") — embedded CV/preview
# content read from profile/jobs files may legitimately contain an @gmail.com address in
# production, and a content-fragile check would false-positive on real data.

def _built_html(sandbox):
    write_tracker(sandbox, [])
    build_dashboard.main()
    return (sandbox / "dashboard" / "index.html").read_text(encoding="utf-8")


def test_built_html_has_no_mailto_form_or_submit_button(sandbox):
    html = _built_html(sandbox)
    assert "mailto:" not in html
    assert not re.search(r"<form\b", html, re.IGNORECASE)
    assert 'type="submit"' not in html.lower()


# fetch()/EventSource()/WebSocket() must only ever target a relative, same-origin path — an
# absolute http(s):// or ws(s):// target would be a way to smuggle a network call (submit or
# otherwise) around the loopback-only server boundary.
_ABSOLUTE_STREAM_TARGET = re.compile(
    r"(?:fetch|new\s+EventSource|new\s+WebSocket)\s*\(\s*[`'\"](?:https?|wss?)://",
    re.IGNORECASE,
)


def test_built_html_fetch_and_stream_targets_are_relative_same_origin(sandbox):
    html = _built_html(sandbox)
    assert not _ABSOLUTE_STREAM_TARGET.search(html), (
        "fetch()/EventSource()/WebSocket() must target a relative, same-origin path, not an "
        "absolute http(s)/ws(s) URL"
    )


# Every path literal actually passed to postJSON()/fetch()/EventSource() (i.e. a real network
# call site, not incidental slash-prefixed prose like the "/board" slash-command example in the
# Actions & Prompts tab) must both (1) already be one of this server's own known routes, and
# (2) not match the submit/mail intents — guards against a future slice wiring a new-looking
# path into the client JS without a matching, charter-checked server route.
_ROUTE_CALL_TARGET = re.compile(
    r"""(?:postJSON|fetch|new\s+EventSource)\s*\(\s*[`'"](/[A-Za-z0-9_\-./]*)""",
)


def test_built_html_route_call_targets_are_known_and_not_submit_or_mail_shaped(sandbox):
    html = _built_html(sandbox)
    known_routes = {path for _m, path in server.ROUTES} | {path for _m, path in server.POST_ROUTES}
    targets = set(_ROUTE_CALL_TARGET.findall(html))
    assert targets, "expected at least one postJSON()/fetch()/EventSource() call target in the built HTML"
    for token in targets:
        assert not re.search(no_autosubmit.INTENT, token), f"route call target {token!r} matches submit-intent regex"
        assert not re.search(server.MAIL_INTENT, token), f"route call target {token!r} matches mail-intent regex"
        assert token in known_routes, f"route call target {token!r} is not one of server.ROUTES/POST_ROUTES"
