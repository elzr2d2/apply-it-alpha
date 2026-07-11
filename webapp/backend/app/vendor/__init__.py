"""Vendored copies of `scripts/` modules the webapp backend depends on.

These are byte-for-byte copies (guarded by `webapp/backend/tests/test_vendor_sync.py`) of the
repo's deterministic, no-AI-call scripts, kept here so the backend package is self-contained and
does not `sys.path.insert` into the parent repo's `scripts/` directory. The originals under
`scripts/` remain the source of truth — copy changes there over here, never edit in place.
"""
