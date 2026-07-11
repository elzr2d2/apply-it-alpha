"""Shared fixtures. scripts/ is not a package, so we add it (and tests/) to sys.path,
then inject a tmp ROOT into each script module so no test touches the real repo data."""
import sys
from pathlib import Path
import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import add_job, status, build_dashboard, match_job, episodes, sync_positioning  # noqa: E402
import performance_analytics  # noqa: E402
import server, set_master_cv  # noqa: E402


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """Redirect every script's ROOT to an isolated tmp dir. Returns that dir."""
    monkeypatch.setattr(add_job, "ROOT", tmp_path)
    monkeypatch.setattr(status, "ROOT", tmp_path)
    monkeypatch.setattr(build_dashboard, "ROOT", tmp_path)
    monkeypatch.setattr(match_job, "ROOT", tmp_path)
    monkeypatch.setattr(episodes, "ROOT", tmp_path)
    monkeypatch.setattr(sync_positioning, "ROOT", tmp_path)
    monkeypatch.setattr(performance_analytics, "ROOT", tmp_path)
    monkeypatch.setattr(server, "ROOT", tmp_path)
    monkeypatch.setattr(set_master_cv, "ROOT", tmp_path)
    return tmp_path
