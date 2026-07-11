"""Discovery source adapters (LinkedIn dork over Google CSE, greenhouse/comeet URL parsers) and
their shared SQLite-backed store/config. Greenfield per docs/adr/0004-allowlisted-search-api-execution.md.

Every module here takes explicit paths/connections (dependency injection) instead of a
module-level ROOT or global connection, so tests never need to monkeypatch state and never
touch the real repo `data/` (see .planning/LINKEDIN-DORK-PLAN.md risks R6/R7).
"""
