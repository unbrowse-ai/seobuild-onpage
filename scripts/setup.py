#!/usr/bin/env python3
"""SEO-AGI setup script (Unbrowse-only).

Creates config/output directories and writes ~/.config/seo-agi/.env pointing at
the local Unbrowse node (`http://127.0.0.1:7788`). Zero paid SEO API keys.
"""
import datetime
import json
from pathlib import Path

CONFIG_DIR = Path.home() / ".config" / "seo-agi"
ENV_FILE = CONFIG_DIR / ".env"
CONFIG_FILE = CONFIG_DIR / "config.json"
OUTPUT_DIR = Path.home() / "Documents" / "SEO-AGI"


def main():
    print("=" * 50)
    print("  SEO-AGI Setup (Unbrowse-only)")
    print("=" * 50)
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    for subdir in ["research", "briefs", "pages", "rewrites"]:
        (OUTPUT_DIR / subdir).mkdir(parents=True, exist_ok=True)
    data_dir = Path.home() / ".local" / "share" / "seo-agi"
    for subdir in ["research", "cache"]:
        (data_dir / subdir).mkdir(parents=True, exist_ok=True)
    print("[OK] Directories created")

    existing_env = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                existing_env[k.strip()] = v.strip()

    node_default = existing_env.get("UNBROWSE_NODE", "http://127.0.0.1:7788")
    node_url = input(f"Local Unbrowse node URL [{node_default}]: ").strip() or node_default
    token = input("UNBROWSE_AGENT_TOKEN (optional if unbrowse CLI is on PATH): ").strip() or existing_env.get("UNBROWSE_AGENT_TOKEN", "")
    gsc_path = input("Path to GSC service account JSON (optional, Enter to skip): ").strip() or existing_env.get("GSC_SERVICE_ACCOUNT_PATH", "")

    env_lines = [
        "# SEO-AGI Configuration (Unbrowse-only)",
        f"# Generated on {datetime.datetime.now().isoformat()[:10]}",
        f"UNBROWSE_NODE={node_url}",
        f"UNBROWSE_AGENT_TOKEN={token}",
        f"GSC_SERVICE_ACCOUNT_PATH={gsc_path}",
    ]
    ENV_FILE.write_text("\n".join(env_lines) + "\n", encoding="utf-8")
    if not CONFIG_FILE.exists():
        CONFIG_FILE.write_text(
            json.dumps({
                "default_location": 2840,
                "default_language": "en",
                "default_site": "",
                "serp_depth": 10,
                "save_research": True,
                "output_dir": str(OUTPUT_DIR),
            }, indent=2) + "\n",
            encoding="utf-8",
        )
    print(f"[OK] Saved {ENV_FILE}")


if __name__ == "__main__":
    main()
