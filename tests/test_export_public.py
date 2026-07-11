"""export_public.py — slice 5, .planning/SLICE5-EXPORT-PUBLIC-PLAN.md.

Builds a public working tree by allowlist copy -> demo-data injection -> denylist/secret scan.
The scan hard-fails (nonzero exit, nothing promoted to --out) on any personal-data or secret hit.

Uses tests/conftest.py's sys.path setup (scripts/ importable) and monkeypatches
export_public.ROOT to a synthetic source tree built in tmp_path — mirrors the sandbox fixture
(conftest.py) and _stage_demo_pack pattern (test_demo_pack.py). Never touches the real repo.

Secret samples below are built via string concatenation (never a single contiguous literal) so
this test file itself does not contain a live-looking secret — only the runtime-assembled value,
written into a throwaway tmp_path fixture file, ever looks like one.
"""
import json
from pathlib import Path

import pytest

import export_public

DEMO_ID = "2026-07-02__acme-demo__demo-ai-engineer"

# a denylisted term private to this test module's synthetic denylist file (never a real name)
DENY_TERM = "Zorblatt Industries"

# Fabricated (non-real) contact info shaped like the real thing, to exercise the email/phone
# regexes without embedding the actual user's contact details in a tracked file. Built via
# concatenation (like SECRET_SAMPLES above) so this file's own literal text — which is itself
# exported under tests/ — never contains a contiguous non-whitelisted email/phone that would
# self-trip export_public's scan of the real repo.
FAKE_PERSONAL_EMAIL = "jane.smith" + "@" + "personalmail" + ".co"
FAKE_PERSONAL_PHONE = "020" + "-" + "742" + "-" + "3391"

DEMO_EMAIL = "alex.doe@example.com"
DEMO_PHONE = "+1-555-0100"

SECRET_SAMPLES = [
    ("aws", "AKIA" + "IOSFODNN7EXAMPLE"),
    ("openai", "sk-" + "a1b2c3d4e5f6g7h8i9j0"),
    ("anthropic", "sk-ant-" + "a" * 24),
    ("google", "AIza" + "a" * 35),
    ("private_key",
     "-----BEGIN RSA PRIV" + "ATE KEY-----\nMIIBOgIBAAJBAK\n-----END RSA PRIV" + "ATE KEY-----"),
    ("github", "ghp_" + "a" * 36),
]


def _write(path: Path, content: str = "placeholder\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _seed_src(root: Path, extra: dict[str, str] | None = None) -> Path:
    """Build a synthetic source tree with every allowlisted category, the demo pack, and every
    EXCLUDE category (so exclusion tests have something real to look for). `extra` writes
    additional {relative_path: content} files (tests use it to plant secrets/denylist hits)."""
    # --- allowlisted content (INCLUDE_TOP) ---
    _write(root / ".claude" / "agents" / "some-agent.md", "# Some Agent\nDo the thing.\n")
    _write(root / ".claude" / "skills" / "some-skill" / "SKILL.md", "# Some Skill\n")
    _write(root / ".claude" / "commands" / "some-command.md", "# /some-command\n")
    _write(root / ".claude" / "hooks" / "run_hook.sh", "#!/bin/sh\npy \"$@\"\n")
    _write(root / ".claude" / "settings.json", "{}\n")
    _write(root / "scripts" / "hello.py", "def hello():\n    return 'hi'\n")
    _write(root / "tests" / "test_hello.py", "def test_hello():\n    assert True\n")
    _write(root / "docs" / "adr" / "0001-example.md", "# ADR 0001\nAn example decision.\n")
    # Committed dashboard is rendered from the REAL private tracker; the export must overwrite it
    # with a demo-only render, so this sentinel real-company name must NOT survive into the export.
    _write(root / "dashboard" / "index.html",
           "<html><body>REAL_TRACKER_COMPANY_XYZ</body>/*DATA*/null</html>\n")
    _write(root / "pyproject.toml", "[project]\nname = 'job-assistant'\n")
    _write(root / ".gitignore", ".env\n__pycache__/\n")

    # --- demo pack (source for injection) ---
    _write(root / "demo" / "profile" / "cv_master.example.md",
           f"# Alex Doe\nSAMPLE DATA -- fictional profile.\n{DEMO_EMAIL} | {DEMO_PHONE}\n")
    _write(root / "demo" / "profile" / "preferences.example.yaml",
           "# SAMPLE DATA\nroles: [\"AI Engineer\"]\n")
    _write(root / "demo" / "data" / "jobs.json", json.dumps([{
        "id": DEMO_ID, "company": "Acme Demo", "role": "Demo AI Engineer",
        "status": "found", "source": "demo", "notes": "SAMPLE DATA",
    }]))
    for name in ["jd.txt", "analysis.md", "cv_tailored.md", "cover_letter.md"]:
        _write(root / "demo" / "jobs" / DEMO_ID / name, f"SAMPLE DATA -- {name}\n")
    _write(root / "demo" / "jobs" / DEMO_ID / "meta.json",
           json.dumps({"source": "demo", "notes": "SAMPLE DATA", "truth_audit": "PASS"}))

    # --- public docs (source for injection, slice 6) ---
    _write(root / "demo" / "public" / "README.md", "# apply-it (public)\nSAMPLE README.\n")
    _write(root / "demo" / "public" / "CLAUDE.md", "# CLAUDE.md\nSAMPLE public CLAUDE guide.\n")
    _write(root / "demo" / "public" / "LICENSE",
           "MIT License\n\nCopyright (c) 2026 the apply-it-public authors\n")
    _write(root / "demo" / "public" / "memory_README.md",
           "# memory/\nSAMPLE public memory README.\n")

    # --- the denylist itself (private-repo-only; source of DENY_TERM for scan tests) ---
    _write(root / "export_denylist.txt", f"# test denylist\n{DENY_TERM}\n")

    # --- EXCLUDE categories: must never appear in a promoted export ---
    _write(root / ".planning" / "SOME-PLAN.md", "internal planning notes\n")
    _write(root / ".codex" / "hooks" / "thing.py", "# codex-only hook\n")
    _write(root / ".agents" / "skills" / "thing.md", "# agents-only skill\n")
    _write(root / "profile" / "cv_master.md",
           f"# Real Human Name (never exported)\n{FAKE_PERSONAL_EMAIL} | {FAKE_PERSONAL_PHONE}\n")
    _write(root / "data" / "jobs.json", "[]\n")
    _write(root / ".env", "SOME_VALUE=abc123\n")
    _write(root / "tests" / "oracle" / "run_oracle.py", "# oracle harness\n")
    _write(root / "tests" / "learning" / "fixtures" / "real_cv.md", "frozen real-failure artifact\n")
    _write(root / "tests" / "learning" / "cases" / "case.json", "{}\n")
    _write(root / "tests" / "test_codex_hooks.py", "def test_codex():\n    assert True\n")
    _write(root / "scripts" / "__pycache__" / "hello.cpython-311.pyc", "binary-ish\n")
    _write(root / "tests" / "__pycache__" / "test_hello.cpython-311.pyc", "binary-ish\n")
    _write(root / "scripts" / "job_assistant.egg-info" / "PKG-INFO", "Metadata-Version: 2.1\n")

    # --- webapp/ tree (S6): core files to ship, plus decoys that must never survive ---
    _write(root / "webapp" / "backend" / "app" / "config.py",
           "REPO_ROOT = None  # placeholder config\n")
    _write(root / "webapp" / "backend" / "requirements.txt", "fastapi\nuvicorn\n")
    _write(root / "webapp" / "backend" / "tests" / "test_app.py",
           "def test_app():\n    assert True\n")
    _write(root / "webapp" / "frontend" / "src" / "App.tsx",
           "export function App() { return null; }\n")
    _write(root / "webapp" / "frontend" / "package.json",
           json.dumps({"name": "apply-it-frontend", "version": "0.1.0"}))
    _write(root / "webapp" / "dev.py", "# runs backend + frontend dev servers\n")
    _write(root / "webapp" / "README.md", "# apply-it web app (POC)\nSAMPLE.\n")

    # decoys: must never appear in a promoted export
    _write(root / "webapp" / "frontend" / "node_modules" / "pkg" / "package.json",
           json.dumps({"name": "pkg", "author": f"Some Author <{FAKE_PERSONAL_EMAIL}>"}))
    _write(root / "webapp" / "data" / "data" / "jobs.json",
           json.dumps([{"company": DENY_TERM}]))
    _write(root / "webapp" / "frontend" / "dist" / "app.js", "console.log('built');\n")
    _write(root / "webapp" / "backend" / ".webapp" / "applyit.db", "binary-ish sqlite db\n")
    _write(root / "webapp" / "frontend" / "tsconfig.tsbuildinfo", "{}\n")

    for rel, content in (extra or {}).items():
        _write(root / rel, content)

    return root


@pytest.fixture
def public_src(tmp_path, monkeypatch):
    src = _seed_src(tmp_path / "src")
    monkeypatch.setattr(export_public, "ROOT", src)
    return src


def _run(out: Path, force: bool = False) -> int:
    argv = ["--out", str(out)]
    if force:
        argv.append("--force")
    return export_public.main(argv)


def test_clean_tree_promotes_and_matches_allowlist(public_src, tmp_path, capsys):
    out = tmp_path / "out"
    code = _run(out)
    captured = capsys.readouterr()

    assert code == 0, captured.err

    # INCLUDE entries present
    assert (out / ".claude" / "agents" / "some-agent.md").exists()
    assert (out / ".claude" / "skills" / "some-skill" / "SKILL.md").exists()
    assert (out / ".claude" / "commands" / "some-command.md").exists()
    assert (out / ".claude" / "hooks" / "run_hook.sh").exists()
    assert (out / ".claude" / "settings.json").exists()
    assert (out / "scripts" / "hello.py").exists()
    assert (out / "tests" / "test_hello.py").exists()
    assert (out / "docs" / "adr" / "0001-example.md").exists()
    assert (out / "dashboard" / "index.html").exists()
    assert (out / "pyproject.toml").exists()
    assert (out / ".gitignore").exists()

    # demo-injected canonical files
    assert (out / "profile" / "cv_master.example.md").exists()
    assert (out / "data" / "jobs.json").exists()
    assert (out / "jobs" / DEMO_ID / "jd.txt").exists()
    assert (out / "jobs" / DEMO_ID / "meta.json").exists()

    # public-doc-injected canonical files (slice 6)
    assert (out / "README.md").exists()
    assert (out / "LICENSE").exists()
    assert (out / "CLAUDE.md").exists()
    assert (out / "memory" / "README.md").exists()


def test_excludes_never_copied(public_src, tmp_path):
    out = tmp_path / "out"
    assert _run(out) == 0

    assert not (out / ".planning").exists()
    assert not (out / ".codex").exists()
    assert not (out / ".agents").exists()
    assert not (out / "profile" / "cv_master.md").exists()
    # the real data/jobs.json must not have been copied verbatim (only the demo one is present)
    real_jobs_text = (out / "data" / "jobs.json").read_text(encoding="utf-8")
    assert DEMO_ID in real_jobs_text
    assert not (out / ".env").exists()
    assert not (out / "export_denylist.txt").exists()
    assert not (out / "tests" / "oracle").exists()
    assert not (out / "tests" / "learning").exists()
    assert not (out / "tests" / "test_codex_hooks.py").exists()
    for pyc in (out / "scripts").rglob("*.pyc"):
        pytest.fail(f"unexpected .pyc in export: {pyc}")
    for pyc in (out / "tests").rglob("*.pyc"):
        pytest.fail(f"unexpected .pyc in export: {pyc}")
    assert not any((out / "scripts").rglob("__pycache__"))
    assert not any((out / "tests").rglob("__pycache__"))
    assert not any((out / "scripts").rglob("*.egg-info"))


@pytest.mark.parametrize("label, secret", SECRET_SAMPLES, ids=[s[0] for s in SECRET_SAMPLES])
def test_planted_secret_hard_fails(tmp_path, monkeypatch, label, secret, capsys):
    src = _seed_src(tmp_path / "src", extra={"scripts/leaky.py": f"LEAKED = {secret!r}\n"})
    monkeypatch.setattr(export_public, "ROOT", src)
    out = tmp_path / "out"

    code = _run(out)
    captured = capsys.readouterr()

    assert code != 0
    assert not out.exists()
    found_lines = [line for line in captured.err.splitlines() if line.startswith("FOUND:")]
    assert any("leaky.py" in line for line in found_lines), captured.err


def test_planted_denylist_name_hard_fails(tmp_path, monkeypatch):
    src = _seed_src(tmp_path / "src",
                     extra={"scripts/leaky_name.py": f"# client: {DENY_TERM}\n"})
    monkeypatch.setattr(export_public, "ROOT", src)
    out = tmp_path / "out"

    code = _run(out)

    assert code != 0
    assert not out.exists()


def test_planted_denylist_name_in_public_doc_hard_fails(tmp_path, monkeypatch):
    """Public docs (demo/public/*) are injected into the staged tree BEFORE scan_tree runs, so a
    denylist hit inside one of them must hard-fail the export exactly like a hit anywhere else —
    proving public docs are scanned, not trusted."""
    src = _seed_src(tmp_path / "src",
                     extra={"demo/public/README.md": f"# apply-it (public)\nclient: {DENY_TERM}\n"})
    monkeypatch.setattr(export_public, "ROOT", src)
    out = tmp_path / "out"

    code = _run(out)

    assert code != 0
    assert not out.exists()


def test_planted_real_email_and_phone_fail(tmp_path, monkeypatch):
    src = _seed_src(tmp_path / "src", extra={
        "scripts/leaky_contact.py":
            f"# contact {FAKE_PERSONAL_EMAIL} or {FAKE_PERSONAL_PHONE}\n",
    })
    monkeypatch.setattr(export_public, "ROOT", src)
    out = tmp_path / "out"

    code = _run(out)

    assert code != 0
    assert not out.exists()


def test_demo_example_email_and_phone_do_not_trip_scan(public_src, tmp_path):
    # already embedded in the demo pack via _seed_src; also prove it directly in an
    # ordinary allowlisted file, independent of the demo-pack injection path.
    _write(public_src / "docs" / "adr" / "0002-whitelist-proof.md",
           f"contact sample: {DEMO_EMAIL} / {DEMO_PHONE}\n")
    out = tmp_path / "out"

    code = _run(out)

    assert code == 0
    assert (out / "docs" / "adr" / "0002-whitelist-proof.md").exists()


def test_dashboard_rebuilt_from_demo_not_real(public_src, tmp_path):
    """The committed dashboard/index.html is rendered from the real private tracker; the export
    must overwrite it with a demo-only render. The sentinel real-company name planted in the
    source dashboard must be gone, and the demo tracker's company must be present."""
    out = tmp_path / "out"
    assert _run(out) == 0

    html = (out / "dashboard" / "index.html").read_text(encoding="utf-8")
    assert "REAL_TRACKER_COMPANY_XYZ" not in html
    assert "Acme Demo" in html


def test_dotexample_tld_email_does_not_trip_scan(public_src, tmp_path):
    """RFC 6761 reserves the whole `.example` TLD for fiction, so an address under any
    `<label>.example` domain is never a real person's and must not block a clean export."""
    _write(public_src / "docs" / "adr" / "0003-example-tld.md",
           "recruiter contact: hr@ubercorp.example\n")
    out = tmp_path / "out"

    assert _run(out) == 0
    assert (out / "docs" / "adr" / "0003-example-tld.md").exists()


def _fingerprint(tree: Path) -> dict[str, bytes]:
    return {
        p.relative_to(tree).as_posix(): p.read_bytes()
        for p in sorted(tree.rglob("*")) if p.is_file()
    }


def test_webapp_core_files_shipped(public_src, tmp_path):
    out = tmp_path / "out"
    assert _run(out) == 0

    assert (out / "webapp" / "backend" / "app" / "config.py").exists()
    assert (out / "webapp" / "backend" / "requirements.txt").exists()
    assert (out / "webapp" / "backend" / "tests" / "test_app.py").exists()
    assert (out / "webapp" / "frontend" / "src" / "App.tsx").exists()
    assert (out / "webapp" / "frontend" / "package.json").exists()
    assert (out / "webapp" / "dev.py").exists()
    assert (out / "webapp" / "README.md").exists()


def test_webapp_excludes_never_copied_and_export_still_clean(public_src, tmp_path):
    out = tmp_path / "out"
    code = _run(out)

    assert code == 0
    assert not (out / "webapp" / "frontend" / "node_modules").exists()
    assert not (out / "webapp" / "data").exists()
    assert not (out / "webapp" / "frontend" / "dist").exists()
    assert not (out / "webapp" / "backend" / ".webapp").exists()
    assert not any((out / "webapp").rglob("*.tsbuildinfo"))


def test_planted_secret_in_webapp_file_hard_fails(tmp_path, monkeypatch, capsys):
    secret = "sk-ant-" + "a" * 24
    src = _seed_src(tmp_path / "src", extra={
        "webapp/backend/app/leaky.py": f"LEAKED = {secret!r}\n",
    })
    monkeypatch.setattr(export_public, "ROOT", src)
    out = tmp_path / "out"

    code = _run(out)
    captured = capsys.readouterr()

    assert code != 0
    assert not out.exists()
    found_lines = [line for line in captured.err.splitlines() if line.startswith("FOUND:")]
    assert any("leaky.py" in line for line in found_lines), captured.err


def test_demo_root_shipped_wholesale_for_webapp_demo_flag(public_src, tmp_path):
    """The webapp's --demo flag resolves demo/ as a directory relative to the export root,
    independent of the individual profile//data//jobs/ file injections — demo/ itself must ship."""
    out = tmp_path / "out"
    assert _run(out) == 0

    demo_jobs = json.loads((out / "demo" / "data" / "jobs.json").read_text(encoding="utf-8"))
    assert any(job["id"] == DEMO_ID for job in demo_jobs)
    assert (out / "demo" / "profile" / "cv_master.example.md").exists()
    assert (out / "demo" / "jobs" / DEMO_ID / "jd.txt").exists()


def test_rerun_is_idempotent(public_src, tmp_path):
    out = tmp_path / "out"
    assert _run(out) == 0
    first = _fingerprint(out)

    assert _run(out, force=True) == 0
    second = _fingerprint(out)

    assert first == second
