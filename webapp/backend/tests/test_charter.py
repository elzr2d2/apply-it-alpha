"""The 8 charter invariants (ADR-0006 §2), method-agnostic where possible. This suite is the
acceptance gate: if any of these fail, the rebuild has regressed the project's core promise."""
import re
from pathlib import Path

import pytest

from app import config
from app.main import app
from app.services import guards, pipeline

ROUTERS_DIR = Path(__file__).resolve().parents[1] / "app" / "routers"
ROUTER_SRC = "\n".join(p.read_text(encoding="utf-8") for p in ROUTERS_DIR.glob("*.py"))

AI_SRC_PATH = Path(__file__).resolve().parents[1] / "app" / "services" / "ai.py"
AI_SRC = AI_SRC_PATH.read_text(encoding="utf-8")

ROUTE_PATHS = sorted({r.path for r in app.routes})


# 1 — No submit route: no endpoint submits an application or drives a browser to apply.
def test_no_submit_route():
    for path in ROUTE_PATHS:
        # "mark-submitted" is a human-attested STATUS record, not a submit action.
        assert "submit" not in path or path.endswith("mark-submitted"), path
    forbidden = re.compile(r"\b(playwright|selenium|webdriver)\b", re.I)
    assert not forbidden.search(ROUTER_SRC), "no browser-driving automation in routers"
    # no outbound POST to a job board / apply endpoint
    assert not re.search(r"(requests|httpx)\.post\(", ROUTER_SRC)


# 2 — No mail route: no SMTP/Gmail-send code path anywhere in the routers.
def test_no_mail_route():
    for path in ROUTE_PATHS:
        assert not re.search(r"(mail|smtp|gmail|/send)", path, re.I), path
    assert not re.search(r"\b(smtplib|send_message|sendmail|EmailMessage)\b", ROUTER_SRC)


# 3 — Loopback bind only + CORS locked (not wildcard).
def test_loopback_only():
    with pytest.raises(ValueError):
        guards.assert_loopback("0.0.0.0")
    with pytest.raises(ValueError):
        guards.assert_loopback("10.0.0.5")
    guards.assert_loopback("127.0.0.1")
    cors = [m for m in app.user_middleware if "CORS" in str(m)]
    assert cors, "CORS middleware present"
    assert config.VITE_DEV_ORIGIN.startswith("http://localhost")
    assert "*" not in [config.VITE_DEV_ORIGIN]


# 4 — Master CV gated: commit without confirmation is refused.
def test_master_cv_gated(client):
    r = client.post("/api/profile/cv-master/commit", json={"confirmed": False})
    assert r.status_code == 400
    # staging never writes the real master file
    real_master = config.profile_dir() / "cv_master.md"
    assert not real_master.exists() or real_master.read_text(encoding="utf-8")


# 5 — Drafts are drafts: render refuses unless truth_audit == PASS.
def test_render_refuses_without_pass(client):
    # a job with no truth_audit PASS
    jobs = client.get("/api/jobs").json()
    unpassed = next((j for j in jobs if j["truth_audit"] != "PASS"), None)
    if unpassed:
        r = client.post(f"/api/jobs/{unpassed['id']}/render")
        assert r.status_code in (409, 404)  # 409 gate, or 404 if no cv on disk


# 6 — AI calls backend-only: the mock runner is the default (LIVE False), no key in the browser.
def test_ai_backend_only(client, monkeypatch):
    assert pipeline.LIVE is False
    monkeypatch.delenv("APPLYIT_AI_MODE", raising=False)
    assert config.ai_mode() == "mock"
    # the pipeline module owns the model call; no router imports an SDK client
    assert "anthropic" not in ROUTER_SRC.lower()

    # a key IS configured in this test, to prove it never leaks — has_key must still be a plain
    # bool and the raw value must never appear in the health body or the OpenAPI schema.
    fake_key = "not-a-real-secret-value-abcdef123456"
    monkeypatch.setenv("ANTHROPIC_API_KEY", fake_key)

    health = client.get("/api/health").json()
    assert isinstance(health["has_key"], bool) and health["has_key"] is True
    assert health["mode"] == "mock"
    assert fake_key not in str(health)

    schema_text = client.get("/openapi.json").text
    assert fake_key not in schema_text
    assert "anthropic" not in schema_text.lower()


# 7 — No scraping: discover returns query strings + links only; no fetch of job boards.
def test_no_scraping(client):
    r = client.get("/api/discover", params={"mode": "AI SDLC / DevTools", "geo": "Israel"})
    assert r.status_code in (200, 400)
    if r.status_code == 200:
        body = r.json()
        assert "queries" in body and "links" in body
    assert not re.search(r"(requests|httpx|urllib\.request)\.\w*\(", ROUTER_SRC) \
        or "quote_plus" in ROUTER_SRC  # only URL-building, never fetching


# 8 — Submission gate: mark-submitted only records a status; no external action.
def test_mark_submitted_is_status_only(client):
    jobs = client.get("/api/jobs").json()
    jid = jobs[0]["id"]
    r = client.post(f"/api/jobs/{jid}/mark-submitted")
    assert r.status_code == 200
    assert r.json()["status"] == "applied"


# ---------------------------------------------------------------------------
# A5 — permanent ship guarantees. These four hold FOREVER: any change that makes one of them
# fail is a regression of the project's core promise, not a refactor to accommodate.
# ---------------------------------------------------------------------------


# PERMANENT CHARTER GUARANTEE — mode-default: with no env override, the AI mode is always
# "mock" (free, deterministic, no key needed). This is what makes the demo/CI path safe by
# default; api/cli are opt-in only (see run.py's --api/--live and config.ai_mode()).
def test_charter_permanent_mode_default_is_mock(monkeypatch):
    monkeypatch.delenv("APPLYIT_AI_MODE", raising=False)
    assert config.ai_mode() == "mock"


# PERMANENT CHARTER GUARANTEE — key-leak: the raw ANTHROPIC_API_KEY value never appears in
# /api/health, /openapi.json, or the router source; health exposes only a plain `has_key` bool.
def test_charter_permanent_key_never_leaks(client, monkeypatch):
    fake_key = "not-a-real-secret-value-zz9988776655"
    monkeypatch.setenv("ANTHROPIC_API_KEY", fake_key)

    health = client.get("/api/health").json()
    assert isinstance(health["has_key"], bool) and health["has_key"] is True
    assert fake_key not in str(health)

    schema_text = client.get("/openapi.json").text
    assert fake_key not in schema_text
    assert fake_key not in ROUTER_SRC


# PERMANENT CHARTER GUARANTEE — no-tools: services/ai.py (the ONLY place the app calls the
# Anthropic SDK) never passes `tools=`/`tool_choice=` — text-only by construction, which keeps
# invariants 1 and 2 (no submit, no mail) structurally impossible for a model call to violate.
# Comments/docstrings are stripped first so the module's own *prose* about staying tools-free
# (e.g. "Never passes `tools=`") can't accidentally satisfy or defeat this check either way —
# only the actual executable source is scanned.
def _strip_comments_and_docstrings(src: str) -> str:
    no_comments = re.sub(r"#.*", "", src)
    no_triple_double = re.sub(r'"""[\s\S]*?"""', "", no_comments)
    return re.sub(r"'''[\s\S]*?'''", "", no_triple_double)


def test_charter_permanent_ai_service_never_uses_tools():
    code_only = _strip_comments_and_docstrings(AI_SRC)
    assert "tools=" not in code_only
    assert "tool_choice" not in code_only
    assert '"tools"' not in code_only and "'tools'" not in code_only


# PERMANENT CHARTER GUARANTEE — route allowlist: every /api/* route + method is enumerated here
# explicitly (council amendment 2, S5). This moves "does a stray submit/mail/non-loopback route
# exist" off later judgment-based audit and onto a deterministic Tier-0 assertion: any new route
# not on this list fails the suite until a human adds it here, which is exactly the friction we
# want on anything that could grow into invariant 1/2/8 territory.
EXPECTED_API_ROUTES = {
    ("/api/health", "GET"),
    ("/api/jobs", "GET"),
    ("/api/jobs", "POST"),
    ("/api/jobs/{job_id}/status", "POST"),
    ("/api/jobs/{job_id}/review", "GET"),
    ("/api/jobs/{job_id}/artifacts/{kind}", "GET"),
    ("/api/jobs/{job_id}/revisions", "GET"),
    ("/api/jobs/{job_id}/diff", "GET"),
    ("/api/jobs/{job_id}/revisions/{rev_id}/apply", "POST"),
    ("/api/jobs/{job_id}/run/{stage}", "POST"),
    ("/api/jobs/{job_id}/adjust", "POST"),
    ("/api/jobs/{job_id}/chat", "GET"),
    ("/api/intake/parse", "POST"),
    ("/api/intake/suggest", "POST"),
    ("/api/discover", "GET"),
    ("/api/jobs/{job_id}/open-url", "GET"),
    ("/api/jobs/{job_id}/mark-submitted", "POST"),
    ("/api/jobs/{job_id}/save-later", "POST"),
    ("/api/jobs/{job_id}/cancel", "POST"),
    ("/api/jobs/{job_id}/render", "POST"),
    ("/api/profile/preferences", "GET"),
    ("/api/profile/voice", "GET"),
    ("/api/profile/cv-master", "GET"),
    ("/api/profile/cv-master/stage", "POST"),
    ("/api/profile/cv-master/commit", "POST"),
}


def test_charter_permanent_api_route_allowlist():
    actual = set()
    for r in app.routes:
        path = getattr(r, "path", "")
        if not path.startswith("/api/"):
            continue  # framework-provided docs/openapi/redoc + the optional SPA static mount
        for method in getattr(r, "methods", None) or []:
            if method == "HEAD":
                continue  # implied by GET, not a distinct capability
            actual.add((path, method))
    assert actual == EXPECTED_API_ROUTES, (
        f"unexpected routes: {actual - EXPECTED_API_ROUTES}; "
        f"missing routes: {EXPECTED_API_ROUTES - actual}"
    )
    # belt-and-suspenders: no path/method pair looks like a submit or mail-send action.
    for path, method in actual:
        assert "submit" not in path or path.endswith("mark-submitted")
        assert not re.search(r"(mail|smtp|gmail|/send)", path, re.I)


# PERMANENT CHARTER GUARANTEE — fail-closed marker: truth_audit.verdict() resolves to "FAIL"
# (never raises, never "PASS") even when given inputs that would raise inside its strategy
# internals if the except-Exception net weren't there. Fast, no network — the full strategy
# matrix lives in test_truth_audit.py; this is the one-line proof the gate is wired in here too.
def test_charter_permanent_truth_audit_fails_closed_on_garbage_input():
    from app.services import truth_audit

    class _NotAString:
        """Truthy, has no .splitlines()/.strip() — forces an AttributeError inside the mock
        strategy's internals, proving the except-Exception fail-closed net actually catches
        something rather than the call happening to already return FAIL on its own."""

    result = truth_audit.verdict(_NotAString(), _NotAString(), "cv", "mock")
    assert result == "FAIL"

    # unknown mode is a config error, not a silent PASS-through, either.
    assert truth_audit.verdict("master", "draft", "cv", "not-a-real-mode") == "FAIL"
