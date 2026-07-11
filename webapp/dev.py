#!/usr/bin/env python3
"""One-command dev launcher for the apply-it web app POC.

Starts the FastAPI backend (loopback :8000, default data root `webapp/data/` — gitignored,
auto-created empty, zero-config) and the Vite dev server (:5173), then prints the URL to open.
Ctrl-C stops both. This is a convenience wrapper — you can also run the two processes yourself
(see webapp/README.md).

    py webapp/dev.py            # mock pipeline (fast, free), fresh webapp/data/ root
    py webapp/dev.py --demo     # use the PII-free demo/ sample data root instead
    py webapp/dev.py --real     # use the repo's REAL profile//data//jobs/ tree (confirm prompt)
    py webapp/dev.py --live     # real claude -p /apply agent pipeline (costed)
    py webapp/dev.py --api      # real Anthropic SDK generation stages (costed, needs key)
"""
import argparse
import socket
import subprocess
import sys
import time
from pathlib import Path

# Windows consoles default to cp1252, which can't encode the arrow/box glyphs below and crashes
# the launcher after it has already spawned the child processes. Force utf-8 on our own streams.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

HERE = Path(__file__).resolve().parent
REPO = HERE.parent

FRONTEND_PORT = 5173


def _port_in_use(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) == 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--live", action="store_true",
                    help="real claude -p /apply agent pipeline (costed)")
    ap.add_argument("--api", action="store_true",
                    help="real Anthropic SDK generation stages (costed, needs ANTHROPIC_API_KEY)")
    ap.add_argument("--demo", action="store_true",
                     help="use the PII-free demo/ sample data root instead of webapp/data/ "
                          "(wins over any ambient APPLYIT_DATA_ROOT)")
    ap.add_argument("--real", action="store_true",
                     help="use the repo's REAL profile//data//jobs/ tree as the data root "
                          "(personal data; asks for confirmation, wins over any ambient "
                          "APPLYIT_DATA_ROOT)")
    args = ap.parse_args()
    if args.live and args.api:
        ap.error("--live and --api are mutually exclusive")
    if args.demo and args.real:
        ap.error("--demo and --real are mutually exclusive")

    # CLAUDE.md requires explicit human sign-off before the webapp touches the real data root.
    # The typed confirmation below IS that sign-off; a piped/empty stdin therefore aborts.
    if args.real:
        print("[dev] --real points the webapp at the repo's REAL data root:")
        print("[dev]   profile/ (incl. cv_master.md), data/jobs.json, jobs/ -- personal data.")
        print("[dev]   The webapp's master-CV save flow will write the real profile/cv_master.md.")
        try:
            answer = input("[dev] type 'real' to confirm: ").strip().lower()
        except EOFError:
            answer = ""
        if answer != "real":
            print("[dev] aborted -- confirmation not given.")
            return 1

    # Preflight: a stale server on either port silently shadows this launch (the old symptom was
    # a confusing "Port 5173 is already in use" from Vite, deep in the child output).
    conflicts = [p for p in (args.port, FRONTEND_PORT) if _port_in_use(p)]
    if conflicts:
        ports = ", ".join(str(p) for p in conflicts)
        print(f"[dev] port(s) already in use: {ports} -- a dev server is likely already running.")
        print("[dev] stop it first (Ctrl-C in its window, or kill the process), then re-run.")
        return 1

    backend_cmd = [sys.executable, str(HERE / "backend" / "run.py"), "--port", str(args.port)]
    if args.live:
        backend_cmd.append("--live")
    if args.api:
        backend_cmd.append("--api")
    if args.demo:
        backend_cmd.append("--demo")
    if args.real:
        backend_cmd.append("--real")
    npm = "npm.cmd" if sys.platform == "win32" else "npm"
    frontend_cmd = [npm, "run", "dev"]

    mode = "cli (live claude -p)" if args.live else "api (Anthropic SDK)" if args.api else "mock"
    print(f"[dev] AI mode: {mode}")
    print(f"[dev] starting backend: {' '.join(backend_cmd)}")
    backend = subprocess.Popen(backend_cmd, cwd=str(REPO))
    time.sleep(2)
    print(f"[dev] starting frontend: {' '.join(frontend_cmd)} (cwd={HERE / 'frontend'})")
    frontend = subprocess.Popen(frontend_cmd, cwd=str(HERE / "frontend"))

    print("\n[dev]  ->  open http://localhost:5173   (backend API on http://127.0.0.1:%d)\n" % args.port)
    try:
        frontend.wait()
    except KeyboardInterrupt:
        pass
    finally:
        for p in (frontend, backend):
            p.terminate()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
