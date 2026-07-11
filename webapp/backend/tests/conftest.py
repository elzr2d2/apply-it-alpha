"""Test fixtures: run the app against a throwaway COPY of the demo data pack so status writes
never mutate the checked-in sample, and the sqlite db lands in tmp."""
import shutil
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND.parents[1]
sys.path.insert(0, str(BACKEND))


@pytest.fixture()
def tmp_data_root(tmp_path, monkeypatch):
    """Throwaway copy of the demo data pack; sets APPLYIT_DATA_ROOT (+ sibling env vars) and
    returns the data root path so tests can stat/write files directly."""
    data_root = tmp_path / "data_root"
    shutil.copytree(REPO_ROOT / "demo", data_root)
    monkeypatch.setenv("APPLYIT_DATA_ROOT", str(data_root))
    monkeypatch.setenv("APPLYIT_DB_PATH", str(tmp_path / "applyit.db"))
    monkeypatch.setenv("APPLYIT_USAGE_LOG", str(tmp_path / "agent_usage.jsonl"))
    return data_root


@pytest.fixture()
def client(tmp_data_root):
    from app.main import app
    from app.services import pipeline
    pipeline.LIVE = False  # invariant 6 — mock runner in tests, never live

    from fastapi.testclient import TestClient
    with TestClient(app) as c:
        yield c
