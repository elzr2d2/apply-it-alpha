#!/bin/sh
# Cross-platform launcher for Claude Code hook scripts.
#
# Claude Code runs hook `command` strings via `sh -c` on macOS/Linux and via Git Bash on
# Windows (PowerShell only when Git Bash is absent; this project requires Git for Windows,
# so Git Bash is a safe assumption). One POSIX shim here means .claude/settings.json needs
# no per-platform branching.
#
# Usage: sh .claude/hooks/run_hook.sh <script.py> [extra args...]
# Forwards stdin (the hook JSON payload) and the child's exit code unchanged — hooks use
# exit code 2 to block a tool call, so this script must never mask or fall back past it.

script="$1"
if [ -z "$script" ]; then
    echo "run_hook.sh: missing hook script name" >&2
    exit 1
fi
shift

# Hooks dir resolved relative to this script's own location, not CWD, even though Claude
# Code happens to invoke hooks with CWD = project root today.
hooks_dir=$(dirname "$0")

# Dispatch on interpreter PRESENCE only (command -v), never on exit code — an exit-code
# fallback would re-run the hook under a second interpreter and corrupt its exit status.
if command -v py >/dev/null 2>&1; then
    interp="py"
elif command -v python3 >/dev/null 2>&1; then
    interp="python3"
elif command -v python >/dev/null 2>&1; then
    interp="python"
else
    echo "run_hook.sh: no Python interpreter found (tried py, python3, python)" >&2
    exit 1
fi

exec "$interp" "$hooks_dir/$script" "$@"
