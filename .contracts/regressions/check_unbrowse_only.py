#!/usr/bin/env python3
"""Standing regression check: seobuild-onpage uses Unbrowse exclusively (zero DataForSEO/Massive/Ahrefs/SEMRush)."""
import os
import py_compile
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
errors = []

for bad in ("scripts/lib/dataforseo.py", "scripts/lib/massive.py"):
    if os.path.exists(os.path.join(ROOT, bad)):
        errors.append(f"Legacy client still exists: {bad}")

if not os.path.isfile(os.path.join(ROOT, "scripts", "lib", "unbrowse_client.py")):
    errors.append("Missing scripts/lib/unbrowse_client.py")
if not os.path.isfile(os.path.join(ROOT, "scripts", "lib", "unbrowse", "client.py")):
    errors.append("Missing vendored official unbrowse SDK at scripts/lib/unbrowse/client.py")

FORBIDDEN = re.compile(
    r"(api\.dataforseo\.com|render\.joinmassive\.com|DATAFORSEO_LOGIN|DATAFORSEO_PASSWORD|MASSIVE_API_TOKEN|AHREFS_API_KEY|SEMRUSH_API_KEY|DataForSEOClient|MassiveClient|lib\.dataforseo|lib\.massive)",
    re.IGNORECASE,
)

for dp, dirnames, fns in os.walk(ROOT):
    dirnames[:] = [d for d in dirnames if d not in (".git", ".contracts", ".contract-runs", "__pycache__", ".venv", "unbrowse", "fixtures")]
    for fn in fns:
        if fn == "CHANGELOG.md" or not fn.endswith((".py", ".md", ".example")):
            continue
        fp = os.path.join(dp, fn)
        rel = os.path.relpath(fp, ROOT)
        txt = open(fp, encoding="utf-8", errors="replace").read()
        for m in FORBIDDEN.finditer(txt):
            line = txt.count("\n", 0, m.start()) + 1
            errors.append(f"Forbidden legacy ref '{m.group(0)}' at {rel}:{line}")

for dp, dirnames, fns in os.walk(os.path.join(ROOT, "scripts")):
    dirnames[:] = [d for d in dirnames if d not in ("__pycache__", "unbrowse")]
    for fn in fns:
        if fn.endswith(".py"):
            try:
                py_compile.compile(os.path.join(dp, fn), doraise=True)
            except py_compile.PyCompileError as exc:
                errors.append(f"Syntax error in {fn}: {exc}")

if not os.path.isfile(os.path.join(ROOT, ".github", "workflows", "main-source-guard.yml")):
    errors.append("Missing .github/workflows/main-source-guard.yml")
agents_md = os.path.join(ROOT, "AGENTS.md")
if not os.path.isfile(agents_md) or "Branching rules (mandatory)" not in open(agents_md, encoding="utf-8").read():
    errors.append("Missing mandatory branching rules in AGENTS.md")

if errors:
    print(f"FAIL: {len(errors)} violation(s):")
    for e in errors[:30]:
        print(f"  - {e}")
    sys.exit(1)

print("PASS: seobuild-onpage is strictly Unbrowse-only (0 DataForSEO/Massive/Ahrefs/SEMRush refs, vendored SDK present, syntax valid, governance present)")
