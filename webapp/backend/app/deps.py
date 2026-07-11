"""FastAPI dependencies: a per-request SQLite connection."""
from __future__ import annotations

from .db import connect


def get_conn():
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()
