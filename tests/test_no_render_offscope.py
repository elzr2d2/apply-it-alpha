"""no_render_offscope.py — through its real public interface (stdin JSON -> exit code).
Loaded by file path since .claude/hooks/ is not an importable package.

Off-scope headless-browser automation (ADR-0005) is blocked; the sanctioned lane
(scripts/verify_lead.py, sources/liveness) and playwright dependency install stay allowed."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

_spec = importlib.util.spec_from_file_location(
    "no_render_offscope", ROOT / ".claude" / "hooks" / "no_render_offscope.py")
no_render_offscope = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(no_render_offscope)


def run(monkeypatch, command: str) -> int:
    payload = json.dumps({"tool_input": {"command": command}})
    monkeypatch.setattr(sys, "stdin", type("S", (), {"read": lambda self=None: payload})())
    monkeypatch.setattr(json, "load", lambda f: json.loads(payload))
    with pytest.raises(SystemExit) as e:
        no_render_offscope.main()
    return e.value.code


# --- Off-scope headless-browser automation must block (exit 2) ---

@pytest.mark.parametrize("command", [
    "playwright test e2e.spec.ts",
    "py -m playwright codegen https://x",
    "chromium --headless https://linkedin.com",
    "chrome --headless=new https://x",
    "selenium-side-runner x",
    "node puppeteer_script.js",
])
def test_offscope_headless_browser_commands_block(monkeypatch, command):
    assert run(monkeypatch, command) == 2


# --- Sanctioned lane + dependency install must NOT block (exit 0) ---

@pytest.mark.parametrize("command", [
    "py scripts/verify_lead.py https://www.comeet.com/jobs/x/123",
    "py scripts\\verify_lead.py https://x",
    "py -m playwright install chromium",
    "playwright install",
    "py -m pytest -q",
    "py scripts/render.py --job x",
    "curl https://example.com",
    "echo chrome",
])
def test_sanctioned_and_unrelated_commands_do_not_block(monkeypatch, command):
    assert run(monkeypatch, command) == 0


def test_non_bash_event_does_not_block(monkeypatch):
    payload = json.dumps({"tool_input": {"file_path": "scripts/example.py", "content": "x"}})
    monkeypatch.setattr(sys, "stdin", type("S", (), {"read": lambda self=None: payload})())
    monkeypatch.setattr(json, "load", lambda f: json.loads(payload))
    with pytest.raises(SystemExit) as e:
        no_render_offscope.main()
    assert e.value.code == 0


def test_garbage_stdin_does_not_block(monkeypatch):
    monkeypatch.setattr(sys, "stdin", type("S", (), {"read": lambda self=None: "not json"})())

    def _raise(_f):
        raise json.JSONDecodeError("bad", "not json", 0)

    monkeypatch.setattr(json, "load", _raise)
    with pytest.raises(SystemExit) as e:
        no_render_offscope.main()
    assert e.value.code == 0


# --- settings.json wiring: both submission and off-scope-render hooks on Bash PreToolUse ---

def test_settings_json_wires_no_render_offscope_alongside_no_autosubmit():
    config = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))

    bash_hook_commands = []
    for group in config["hooks"]["PreToolUse"]:
        if group.get("matcher") == "Bash":
            bash_hook_commands.extend(hook["command"] for hook in group["hooks"])

    assert any("no_autosubmit.py" in c for c in bash_hook_commands)
    assert any("no_render_offscope.py" in c for c in bash_hook_commands)
