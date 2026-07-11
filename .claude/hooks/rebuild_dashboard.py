#!/usr/bin/env python3
"""PostToolUse: rebuild the dashboard whenever the tracker or a meta.json changes."""
import json, sys, subprocess, os
try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)
path = (data.get("tool_input") or {}).get("file_path", "").replace("\\", "/")
if path.endswith("data/jobs.json") or path.endswith("meta.json"):
    root = os.getcwd()
    subprocess.run([sys.executable, os.path.join(root, "scripts", "build_dashboard.py")], check=False)
sys.exit(0)
