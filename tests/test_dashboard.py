"""build_dashboard.main() — through its file-writing interface, ROOT sandboxed.
It substitutes /*DATA*/null with a JSON payload; assert the seeded jobs round-trip
into the embedded payload. Do NOT assert on HTML/CSS internals."""
import importlib.util
import json
import re
from pathlib import Path

import pytest

import build_dashboard
import server
from helpers import write_tracker

# Pin-import no_autosubmit.py's INTENT regex by file path (it's a hook, not a package) — mirrors
# tests/test_charter.py, so the chat-palette route guard below is bound to the SAME pattern that
# governs Bash, not a copy of it.
_spec = importlib.util.spec_from_file_location(
    "no_autosubmit", Path(__file__).resolve().parent.parent / ".claude" / "hooks" / "no_autosubmit.py")
no_autosubmit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(no_autosubmit)


def test_embeds_seeded_jobs_into_the_payload(sandbox):
    jobs = [{"id": "a", "company": "Acme", "role": "QA", "status": "applied"}]
    write_tracker(sandbox, jobs)
    build_dashboard.main()
    html = (sandbox / "dashboard" / "index.html").read_text()

    assert "/*DATA*/null" not in html                     # placeholder was replaced
    m = re.search(r"const D = (\{.*\});", html)
    assert m, "data payload not embedded"
    payload = json.loads(m.group(1))
    assert payload["jobs"] == jobs                         # oracle: the seed
    assert "found" in payload["columns"]                   # column vocab present (spec)


def test_empty_tracker_yields_zero_jobs(sandbox):
    write_tracker(sandbox, [])
    build_dashboard.main()
    html = (sandbox / "dashboard" / "index.html").read_text()
    payload = json.loads(re.search(r"const D = (\{.*\});", html).group(1))
    assert payload["jobs"] == []


def _payload(sandbox):
    html = (sandbox / "dashboard" / "index.html").read_text()
    return json.loads(re.search(r"const D = (\{.*\});", html).group(1))


def test_generated_dashboard_redacts_preview_files_and_profile_inputs(sandbox):
    job_id = "a"
    jobs = [{
        "id": job_id, "company": "Acme", "role": "QA", "status": "applied",
        "files": {
            "analysis": f"jobs/{job_id}/analysis.md",
            "cv_tailored_audit": f"jobs/{job_id}/cv_tailored.md",
            "cover_letter": f"jobs/{job_id}/cover_letter.md",
        },
    }]
    write_tracker(sandbox, jobs)
    job_dir = sandbox / "jobs" / job_id
    job_dir.mkdir(parents=True)
    (job_dir / "analysis.md").write_text("Analysis body", encoding="utf-8")
    (job_dir / "cv_tailored.md").write_text("Tailored CV body", encoding="utf-8")
    (job_dir / "cover_letter.md").write_text("Cover letter body", encoding="utf-8")
    profile_dir = sandbox / "profile"
    profile_dir.mkdir(parents=True)
    (profile_dir / "cv_master.md").write_text("Master CV body", encoding="utf-8")

    build_dashboard.main()
    payload = _payload(sandbox)

    assert payload["previews"][job_id]["analysis"] is None
    assert payload["previews"][job_id]["cv_tailored"] is None
    assert payload["previews"][job_id]["cover_letter"] is None
    assert payload["cv_master"] is None
    assert payload["preferences"] is None
    assert payload["cover_letter_voice"] is None

    html = (sandbox / "dashboard" / "index.html").read_text(encoding="utf-8")
    assert "Analysis body" not in html
    assert "Tailored CV body" not in html
    assert "Cover letter body" not in html
    assert "Master CV body" not in html


def test_private_payload_resolves_declared_files_and_cv_master_for_loopback_server(sandbox):
    job_id = "a"
    jobs = [{
        "id": job_id, "company": "Acme", "role": "QA", "status": "applied",
        "files": {
            "analysis": f"jobs/{job_id}/analysis.md",
            "cv_tailored_audit": f"jobs/{job_id}/cv_tailored.md",
            "cover_letter": f"jobs/{job_id}/cover_letter.md",
        },
    }]
    write_tracker(sandbox, jobs)
    job_dir = sandbox / "jobs" / job_id
    job_dir.mkdir(parents=True)
    (job_dir / "analysis.md").write_text("Analysis body", encoding="utf-8")
    (job_dir / "cv_tailored.md").write_text("Tailored CV body", encoding="utf-8")
    (job_dir / "cover_letter.md").write_text("Cover letter body", encoding="utf-8")
    profile_dir = sandbox / "profile"
    profile_dir.mkdir(parents=True)
    (profile_dir / "cv_master.md").write_text("Master CV body", encoding="utf-8")

    payload = build_dashboard.build_payload(include_private=True)

    assert payload["previews"][job_id]["analysis"] == "Analysis body"
    assert payload["previews"][job_id]["cv_tailored"] == "Tailored CV body"
    assert payload["previews"][job_id]["cover_letter"] == "Cover letter body"
    assert payload["cv_master"] == "Master CV body"


def test_previews_fallback_to_conventional_path_when_files_key_missing(sandbox):
    job_id = "b"
    jobs = [{"id": job_id, "company": "Acme", "role": "QA", "status": "found", "files": {}}]
    write_tracker(sandbox, jobs)
    job_dir = sandbox / "jobs" / job_id
    job_dir.mkdir(parents=True)
    (job_dir / "analysis.md").write_text("Conventional analysis", encoding="utf-8")

    payload = build_dashboard.build_payload(include_private=True)

    assert payload["previews"][job_id]["analysis"] == "Conventional analysis"


def test_missing_preview_files_and_cv_master_are_null(sandbox):
    job_id = "c"
    jobs = [{"id": job_id, "company": "Acme", "role": "QA", "status": "found", "files": {}}]
    write_tracker(sandbox, jobs)

    payload = build_dashboard.build_payload(include_private=True)

    assert payload["previews"][job_id]["analysis"] is None
    assert payload["previews"][job_id]["cv_tailored"] is None
    assert payload["previews"][job_id]["cover_letter"] is None
    assert payload["cv_master"] is None


def test_preview_pane_is_truncated_past_cap(sandbox):
    job_id = "d"
    jobs = [{
        "id": job_id, "company": "Acme", "role": "QA", "status": "found",
        "files": {"analysis": f"jobs/{job_id}/analysis.md"},
    }]
    write_tracker(sandbox, jobs)
    job_dir = sandbox / "jobs" / job_id
    job_dir.mkdir(parents=True)
    (job_dir / "analysis.md").write_text("x" * 25000, encoding="utf-8")

    payload = build_dashboard.build_payload(include_private=True)

    analysis = payload["previews"][job_id]["analysis"]
    assert len(analysis) < 25000
    assert analysis.endswith("[truncated]")


def test_template_exposes_new_surface_ids(sandbox):
    write_tracker(sandbox, [])
    build_dashboard.main()
    html = (sandbox / "dashboard" / "index.html").read_text(encoding="utf-8")

    for needle in [
        'id="profileRail"',
        'id="cvReplaceZone"',
        'id="discoverBox"',
        'id="triageResults"',
        'id="pkgExport"',
        'data-integration="gmail"',
        "Drafts only",
        "drives the pipeline",
        "SOURCE OF TRUTH",
    ]:
        assert needle in html, f"missing surface marker: {needle!r}"


def test_template_has_theme_toggle_and_aria_live_regions(sandbox):
    write_tracker(sandbox, [])
    build_dashboard.main()
    html = (sandbox / "dashboard" / "index.html").read_text(encoding="utf-8")

    assert 'id="themeToggle"' in html
    assert "data-theme" in html          # CSS override block + JS toggle both key off this
    assert 'aria-live="polite"' in html  # pipeline steps / triage results / stage-commit feedback


def test_template_has_no_submit_or_mail_control(sandbox):
    # Control-based checks only (no raw content substrings like "gmail.com"): embedded CV/preview
    # content read from profile/jobs files may legitimately contain an @gmail.com address in
    # production, so a content-fragile substring check would false-positive on real data. The
    # exhaustive charter proof (route-shaped literals, fetch/EventSource/WebSocket targets, POST
    # allow-list) lives in tests/test_charter.py; this test stays scoped to DOM controls.
    write_tracker(sandbox, [])
    build_dashboard.main()
    html = (sandbox / "dashboard" / "index.html").read_text(encoding="utf-8")

    assert "mailto:" not in html
    assert not re.search(r"<form\b", html, re.IGNORECASE)
    assert 'type="submit"' not in html.lower()


def test_kanban_tab_present(sandbox):
    write_tracker(sandbox, [])
    build_dashboard.main()
    html = (sandbox / "dashboard" / "index.html").read_text(encoding="utf-8")

    assert 'data-v="kanban"' in html
    assert 'id="kanban"' in html


def test_kanban_has_six_columns_and_closed_rail(sandbox):
    write_tracker(sandbox, [])
    build_dashboard.main()
    html = (sandbox / "dashboard" / "index.html").read_text(encoding="utf-8")

    for label in ["Found", "To Apply", "Applied", "In Process", "Interview", "Offer"]:
        assert label in html, f"missing kanban column label: {label!r}"
    assert 'id="kanbanClosed"' in html


def test_kanban_cards_are_draggable(sandbox):
    write_tracker(sandbox, [])
    build_dashboard.main()
    html = (sandbox / "dashboard" / "index.html").read_text(encoding="utf-8")

    assert 'draggable="true"' in html
    assert 'data-col=' in html


def test_kanban_closed_rail_rows_are_interactive(sandbox):
    # D1 audit BLOCK: rail rows must be openable (click + keyboard), not display-only.
    write_tracker(sandbox, [])
    build_dashboard.main()
    html = (sandbox / "dashboard" / "index.html").read_text(encoding="utf-8")

    assert re.search(
        r'class="row" data-job="\$\{j\.id\}" draggable="true"\s*\n\s*role="button" tabindex="0"',
        html,
    )
    assert "kanbanClosedBodyEl.addEventListener('click'" in html
    assert "kanbanClosedBodyEl.addEventListener('keydown'" in html


def test_kanban_maps_in_process_to_waiting(sandbox):
    # Locks the In-Process drop decision at source level (.planning/SLICE2-KANBAN-PLAN.md §4):
    # dropping a card on the "In Process" column sets status to "waiting", not "hr_contacted".
    write_tracker(sandbox, [])
    build_dashboard.main()
    html = (sandbox / "dashboard" / "index.html").read_text(encoding="utf-8")

    assert re.search(r"in_process\s*:\s*'waiting'", html)


# --- Slice 3: chat dock (constrained command palette, Q7-locked 8 commands) ---

_CHAT_REGISTRY_RE = re.compile(r"const CHAT_COMMANDS = \{(.*?)\n\};", re.DOTALL)
_CHAT_KEY_RE = re.compile(r"'(/[a-zA-Z-]+)'\s*:")
_CHAT_ROUTE_RE = re.compile(r"route:\s*'([^']+)'")

Q7_EIGHT = {"/help", "/add", "/analyze", "/apply", "/status", "/triage", "/render", "/discover"}


def _chat_registry_block(html):
    m = _CHAT_REGISTRY_RE.search(html)
    assert m, "CHAT_COMMANDS registry marker not found in generated HTML"
    return m.group(1)


def test_chat_dock_present(sandbox):
    write_tracker(sandbox, [])
    build_dashboard.main()
    html = (sandbox / "dashboard" / "index.html").read_text(encoding="utf-8")

    assert 'id="chatFeed"' in html
    assert 'id="chatInput"' in html


def test_chat_palette_is_exactly_the_q7_eight(sandbox):
    write_tracker(sandbox, [])
    build_dashboard.main()
    html = (sandbox / "dashboard" / "index.html").read_text(encoding="utf-8")

    block = _chat_registry_block(html)
    keys = _CHAT_KEY_RE.findall(block)
    assert set(keys) == Q7_EIGHT
    assert len(keys) == 8


@pytest.mark.parametrize("forbidden", ["/submit", "/send", "/mail", "/gmail", "/apply-now"])
def test_chat_has_no_submit_or_send_command(sandbox, forbidden):
    write_tracker(sandbox, [])
    build_dashboard.main()
    html = (sandbox / "dashboard" / "index.html").read_text(encoding="utf-8")

    block = _chat_registry_block(html)
    keys = set(_CHAT_KEY_RE.findall(block))
    assert forbidden not in keys


def test_chat_command_routes_are_known_and_not_submit_shaped(sandbox):
    write_tracker(sandbox, [])
    build_dashboard.main()
    html = (sandbox / "dashboard" / "index.html").read_text(encoding="utf-8")

    block = _chat_registry_block(html)
    routes = _CHAT_ROUTE_RE.findall(block)
    assert routes, "expected at least one route: literal in CHAT_COMMANDS"
    known_routes = {path for _m, path in server.ROUTES} | {path for _m, path in server.POST_ROUTES}
    for route in routes:
        assert route in known_routes, f"chat route {route!r} is not a known server route"
        assert not re.search(no_autosubmit.INTENT, route), f"chat route {route!r} matches submit-intent regex"
        assert not re.search(server.MAIL_INTENT, route), f"chat route {route!r} matches mail-intent regex"


def test_chat_unknown_input_is_suggest_only(sandbox):
    write_tracker(sandbox, [])
    build_dashboard.main()
    html = (sandbox / "dashboard" / "index.html").read_text(encoding="utf-8")

    # the parser's unknown-command branch calls suggestOnly(...) and returns without dispatching
    assert re.search(r"suggestOnly\(trimmed\);\s*return;", html)
    # No dynamic dispatch on the raw token anywhere in the template. These are pure absence
    # checks on the generated HTML string (proving the template never calls eval/window[...]);
    # nothing here executes eval() or any dynamic code.
    assert "window[" not in html
    assert "eval(" not in html


def test_chat_prototype_name_token_is_not_a_command(sandbox):
    # A plain `CHAT_COMMANDS[token]` truthiness check is truthy for inherited Object.prototype
    # keys (constructor, toString, hasOwnProperty, ...), so a token like "constructor" would
    # wrongly skip the suggestion path. The registry lookup must use an own-property check —
    # Object.hasOwn(...) (or the hasOwnProperty.call equivalent) — before ever branching into
    # dispatch, so prototype-name tokens are never treated as a known command.
    write_tracker(sandbox, [])
    build_dashboard.main()
    html = (sandbox / "dashboard" / "index.html").read_text(encoding="utf-8")

    assert re.search(r"Object\.hasOwn\(CHAT_COMMANDS, token\)", html) or re.search(
        r"Object\.prototype\.hasOwnProperty\.call\(CHAT_COMMANDS,\s*token\)", html
    )
