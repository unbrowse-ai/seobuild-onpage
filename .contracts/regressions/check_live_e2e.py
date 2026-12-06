#!/usr/bin/env python3
"""Live E2E regression check for seobuild-onpage against local unbrowse-node (127.0.0.1:7788)."""
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PY = shutil.which("python3.12") or sys.executable


def get_token():
    tok = (os.environ.get("UNBROWSE_AGENT_TOKEN") or "").strip()
    if tok:
        return tok
    if shutil.which("unbrowse-node"):
        p = subprocess.run(["unbrowse-node", "agent", "token"], text=True, capture_output=True)
        if p.returncode == 0 and p.stdout.strip():
            return p.stdout.strip()
    return ""


def main():
    tok = get_token()
    if not tok:
        print("FAIL: UNBROWSE_AGENT_TOKEN unavailable")
        sys.exit(1)
    env = os.environ.copy()
    env.setdefault("UNBROWSE_NODE", "http://127.0.0.1:7788")
    env["UNBROWSE_AGENT_TOKEN"] = tok

    # Run real scripts/research.py live against local unbrowse-node
    cmd = [
        PY,
        os.path.join(ROOT, "scripts", "research.py"),
        "rust programming language",
        "--serp-depth=10",
        "--content-depth=1",
        "--output=json",
    ]
    p = subprocess.run(cmd, env=env, text=True, capture_output=True, timeout=180)
    if p.returncode != 0:
        print(f"FAIL: research.py exited {p.returncode}\nstderr: {p.stderr[-600:]}\nstdout: {p.stdout[-400:]}")
        sys.exit(1)
    data = json.loads(p.stdout)
    if data.get("source") != "unbrowse":
        print(f"FAIL: expected source='unbrowse', got {data.get('source')!r}")
        sys.exit(1)
    organic = (data.get("serp") or {}).get("organic") or []
    related = data.get("related_keywords") or []
    if len(organic) < 3:
        print(f"FAIL: expected >=3 organic results, got {len(organic)}")
        sys.exit(1)
    if len(related) < 2:
        print(f"FAIL: expected >=2 related autocomplete keywords, got {len(related)}")
        sys.exit(1)
    hosts = [x.get("domain") for x in organic[:4]]
    print(
        f"PASS: seobuild-onpage live E2E verified (source=unbrowse, organic={len(organic)}, "
        f"related={len(related)}, intent={data.get('primary_intent')!r}, top_domains={hosts})"
    )


if __name__ == "__main__":
    main()
