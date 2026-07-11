"""FastAPI app factory (ADR-0006). Loopback bind, CORS locked to the Vite dev origin, routers
mounted under /api, SQLite migrated + synced on startup. Serves the built frontend same-origin
when webapp/frontend/dist exists."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from . import config
from .db import connect, migrate
from .routers import actions, chat, discovery, jobs, profile, review, revisions
from .services import guards, pipeline, store


def _bootstrap_data_root() -> None:
    """Idempotent first-run scaffold for the active data root.

    Creates `data_root()`, `jobs_dir()`, and `profile_dir()` if missing, and writes an empty
    `data/jobs.json` skeleton (`"[]\n"`) ONLY when that file does not already exist. Never
    overwrites an existing jobs.json — protects `demo/`, test fixtures, and real roots pointed
    at by APPLYIT_DATA_ROOT. Safe to call on every startup (mkdir is exist_ok, the jobs.json
    write is missing-only).
    """
    config.data_root().mkdir(parents=True, exist_ok=True)
    config.jobs_dir().mkdir(parents=True, exist_ok=True)
    config.profile_dir().mkdir(parents=True, exist_ok=True)
    jobs_json = config.jobs_json_path()
    if not jobs_json.exists():
        jobs_json.parent.mkdir(parents=True, exist_ok=True)
        jobs_json.write_text("[]\n", encoding="utf-8")


@asynccontextmanager
async def _lifespan(app: FastAPI):
    _bootstrap_data_root()
    conn = connect()
    try:
        migrate(conn)
        store.sync_jobs(conn)
    finally:
        conn.close()
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="apply-it local web app", version="0.1.0-poc", lifespan=_lifespan)

    # Invariant 3 — CORS locked to the dev origin only (prod build is same-origin).
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[config.VITE_DEV_ORIGIN],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["*"],
    )

    for r in (jobs.router, review.router, revisions.router, chat.router,
              discovery.router, actions.router, profile.router):
        app.include_router(r)

    @app.get("/api/health")
    def health() -> dict:
        # has_key is a BOOLEAN presence check only — never the key value, prefix, or length.
        return {
            "status": "ok",
            "data_root": str(config.data_root()),
            "mode": config.ai_mode(),
            "has_key": bool(config.anthropic_api_key()),
            "live": pipeline.LIVE,
        }

    if config.FRONTEND_DIST.exists():
        app.mount("/", StaticFiles(directory=str(config.FRONTEND_DIST), html=True), name="spa")

    return app


app = create_app()


def run(host: str = config.HOST, port: int = config.PORT, live: bool = False,
        api: bool = False) -> None:
    """Start the server. `live` and `api` are opt-in flags (mirroring `--live`/`--api`) that set
    APPLYIT_AI_MODE for this process before anything reads it, so `/api/health`'s `mode` field
    and the pipeline dispatch always agree. Neither flag makes an API/CLI call itself at startup
    — `live` routes to the existing costed CLI runner (`_live_run`); `api` routes generation
    stages to a real, costed Anthropic API call via `services.ai.complete` (A4), made only when a
    human actually runs a cv-tailor/cover-letter-writer stage. Default (neither flag) is
    APPLYIT_AI_MODE, or the free deterministic mock if that's unset too."""
    import os
    import uvicorn
    guards.assert_loopback(host)  # invariant 3 — never bind non-loopback
    if live and api:
        raise ValueError("--live and --api are mutually exclusive")
    if live:
        os.environ["APPLYIT_AI_MODE"] = "cli"
    elif api:
        os.environ["APPLYIT_AI_MODE"] = "api"
    mode = config.ai_mode()
    pipeline.set_mode(mode)
    if mode == "cli":
        print("*** CLI MODE: real, costed AI agent runs via the Claude Code CLI ***")
    elif mode == "api":
        print("*** API MODE: real, costed Anthropic API calls via services.ai.complete ***")
    print(f"apply-it web app on http://{host}:{port} (loopback only) · "
          f"data_root={config.data_root()} · mode={mode}")
    uvicorn.run(app, host=host, port=port, log_level="warning")
