"""check_release.py — canonical release runner, tested through main(argv, run=...)
with a fake subprocess runner. Never spawns real test suites or npm."""
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_spec = importlib.util.spec_from_file_location(
    "check_release", Path(__file__).resolve().parent.parent / "scripts" / "check_release.py")
check_release = importlib.util.module_from_spec(_spec)
sys.modules["check_release"] = check_release  # dataclasses resolve annotations via sys.modules
_spec.loader.exec_module(check_release)

EXPECTED_ORDER = [
    "pytest-root", "pytest-backend", "frontend-tests", "frontend-build",
    "oracle", "pip-audit", "npm-audit",
]


class FakeRunner:
    """Records every command; returns per-name exit codes (default 0)."""

    def __init__(self, fail=(), codes=None):
        self.calls = []
        self.fail = set(fail)
        self.codes = codes or {}

    def __call__(self, cmd, cwd=None):
        self.calls.append(cmd)
        name = self._name_for(cmd)
        code = self.codes.get(name, 1 if name in self.fail else 0)
        return SimpleNamespace(returncode=code)

    @staticmethod
    def _name_for(cmd):
        joined = " ".join(str(part) for part in cmd)
        if "run_oracle" in joined:
            return "oracle"
        if "pip_audit" in joined:
            return "pip-audit"
        if "audit" in joined:
            return "npm-audit"
        if "test:run" in joined:
            return "frontend-tests"
        if "build" in joined:
            return "frontend-build"
        if "webapp/backend/tests" in joined:
            return "pytest-backend"
        return "pytest-root"


@pytest.fixture
def full_env(monkeypatch):
    """npm present, pip-audit installed — every check has a real command."""
    monkeypatch.setattr(check_release, "_npm", lambda: "npm")
    monkeypatch.setattr(check_release, "_has_pip_audit", lambda: True)


def test_check_list_matches_contract_order(full_env):
    names = [check.name for check in check_release.build_checks()]
    assert names == EXPECTED_ORDER


def test_all_green_exits_zero(full_env, capsys):
    runner = FakeRunner()
    assert check_release.main([], run=runner) == 0
    out = capsys.readouterr().out
    assert "RELEASE CHECK: PASS" in out
    assert len(runner.calls) == len(EXPECTED_ORDER)


def test_failure_exits_nonzero_and_names_the_check(full_env, capsys):
    assert check_release.main([], run=FakeRunner(fail={"frontend-build"})) == 1
    out = capsys.readouterr().out
    assert "RELEASE CHECK: FAIL" in out
    assert "failed checks: frontend-build" in out


def test_failure_never_skips_later_checks(full_env):
    runner = FakeRunner(fail={"pytest-root"})
    check_release.main([], run=runner)
    assert len(runner.calls) == len(EXPECTED_ORDER)


def test_every_command_is_an_args_list_never_a_shell_string(full_env):
    runner = FakeRunner()
    check_release.main([], run=runner)
    assert all(isinstance(cmd, list) for cmd in runner.calls)
    assert all(isinstance(part, str) for cmd in runner.calls for part in cmd)


def test_missing_pip_audit_skips_without_failing(monkeypatch, capsys):
    monkeypatch.setattr(check_release, "_npm", lambda: "npm")
    monkeypatch.setattr(check_release, "_has_pip_audit", lambda: False)
    runner = FakeRunner()
    assert check_release.main([], run=runner) == 0
    out = capsys.readouterr().out
    assert "SKIP: pip-audit" in out
    assert "pip_audit" not in " ".join(" ".join(c) for c in runner.calls)


def test_strict_turns_skipped_pip_audit_into_failure(monkeypatch, capsys):
    monkeypatch.setattr(check_release, "_npm", lambda: "npm")
    monkeypatch.setattr(check_release, "_has_pip_audit", lambda: False)
    assert check_release.main(["--strict"], run=FakeRunner()) == 1
    assert "failed checks: pip-audit" in capsys.readouterr().out


def test_missing_npm_fails_web_checks_instead_of_skipping(monkeypatch, capsys):
    monkeypatch.setattr(check_release, "_npm", lambda: None)
    monkeypatch.setattr(check_release, "_has_pip_audit", lambda: True)
    assert check_release.main([], run=FakeRunner()) == 1
    out = capsys.readouterr().out
    for name in ("frontend-tests", "frontend-build", "npm-audit"):
        assert f"FAIL: {name}" in out


def test_unlaunchable_command_is_a_failure_not_a_crash(full_env, capsys):
    def broken_runner(cmd, cwd=None):
        raise OSError("simulated missing executable")

    assert check_release.main([], run=broken_runner) == 1
    assert "could not start" in capsys.readouterr().out


def test_list_prints_checks_without_running_anything(full_env, capsys):
    runner = FakeRunner()
    assert check_release.main(["--list"], run=runner) == 0
    assert runner.calls == []
    out = capsys.readouterr().out
    for name in EXPECTED_ORDER:
        assert name in out
