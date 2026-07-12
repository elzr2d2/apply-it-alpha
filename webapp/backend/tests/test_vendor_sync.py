"""Guard: the backend's vendored copies of scripts/ modules must stay byte-identical to the
originals. If this fails, someone edited the vendored copy in place (or the scripts/ original
drifted) instead of re-copying — positioning.py in particular is oracle-governed and must never
silently diverge between the CLI tooling and the webapp."""
from pathlib import Path

import pytest

from app import config

VENDOR_DIR = Path(__file__).resolve().parents[1] / "app" / "vendor"
MODULES = ["positioning.py", "discovery.py", "render.py", "atomic_io.py"]


@pytest.mark.parametrize("name", MODULES)
def test_vendored_module_matches_source(name: str):
    original = config.REPO_ROOT / "scripts" / name
    if not original.exists():
        pytest.skip(f"scripts/{name} not present (extracted/standalone deployment)")
    vendored = VENDOR_DIR / name
    assert vendored.exists(), f"missing vendored copy: {vendored}"
    assert vendored.read_bytes() == original.read_bytes(), (
        f"webapp/backend/app/vendor/{name} has drifted from scripts/{name}; "
        "re-copy the original rather than editing the vendored file in place"
    )
