"""Launcher flag contract for the --real data root: --demo/--real mutual exclusion and the
dev.py confirmation gate (CLAUDE.md human sign-off before the webapp touches real PII).

Subprocess-level because run.py and dev.py are __main__ scripts. Every case here exits before
any server start or port binding: argparse errors and the dev.py confirm prompt both fire
before the port preflight.
"""
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
RUN_PY = REPO_ROOT / "webapp" / "backend" / "run.py"
DEV_PY = REPO_ROOT / "webapp" / "dev.py"


def _run(script: Path, *flags: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(script), *flags],
        cwd=str(REPO_ROOT), stdin=subprocess.DEVNULL,
        capture_output=True, text=True, timeout=30)


def test_run_py_demo_and_real_are_mutually_exclusive():
    proc = _run(RUN_PY, "--demo", "--real")
    assert proc.returncode == 2
    assert "mutually exclusive" in proc.stderr


def test_dev_py_demo_and_real_are_mutually_exclusive():
    proc = _run(DEV_PY, "--demo", "--real")
    assert proc.returncode == 2
    assert "mutually exclusive" in proc.stderr


def test_dev_py_real_without_confirmation_aborts():
    # stdin is closed (DEVNULL), so the confirm prompt gets no answer -> abort, nothing spawned
    proc = _run(DEV_PY, "--real")
    assert proc.returncode == 1
    assert "aborted" in proc.stdout
