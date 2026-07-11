"""SQLite connection + idempotent migration runner (WAL mode).

The schema is applied on every startup via `CREATE TABLE IF NOT EXISTS` (schema.sql), so there
is no separate migration ledger to keep in sync for this POC. `connect()` returns a connection
with `row_factory = sqlite3.Row` so callers get dict-like rows.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from . import config

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def connect() -> sqlite3.Connection:
    path = config.db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def migrate(conn: sqlite3.Connection) -> None:
    """Apply schema.sql (idempotent). Safe to call on every startup."""
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    conn.commit()
