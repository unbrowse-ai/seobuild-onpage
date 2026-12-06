"""
seo-agi environment and configuration loader (Unbrowse-only).
Reads local Unbrowse node settings from ~/.config/seo-agi/.env or os.environ.
"""

import json
import os
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent.parent

OUTPUT_DIR = Path.home() / "Documents" / "SEO-AGI"
DATA_DIR = Path.home() / ".local" / "share" / "seo-agi"
CONFIG_DIR = Path.home() / ".config" / "seo-agi"
ENV_FILE = CONFIG_DIR / ".env"

DEFAULT_UNBROWSE_NODE = "http://127.0.0.1:7788"

DEFAULT_CONFIG = {
    "default_location": 2840,
    "default_language": "en",
    "default_site": "",
    "serp_depth": 10,
    "save_research": True,
    "output_dir": str(OUTPUT_DIR),
}


def load_env() -> dict:
    """Load environment variables from ~/.config/seo-agi/.env overlaid with os.environ."""
    env = {}
    if ENV_FILE.exists():
        with open(ENV_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if value:
                    env[key] = value

    for key in (
        "UNBROWSE_NODE",
        "UNBROWSE_URL",
        "UNBROWSE_AGENT_TOKEN",
        "GSC_SERVICE_ACCOUNT_PATH",
        "GSC_CLIENT_ID",
        "GSC_CLIENT_SECRET",
        "GSC_REFRESH_TOKEN",
    ):
        val = os.environ.get(key)
        if val:
            env[key] = val

    return env


def load_config() -> dict:
    """Load user config merged with defaults."""
    config = DEFAULT_CONFIG.copy()
    config_file = CONFIG_DIR / "config.json"
    if config_file.exists():
        try:
            with open(config_file, "r", encoding="utf-8") as f:
                config.update(json.load(f))
        except (json.JSONDecodeError, IOError):
            pass
    return config


def get_credentials() -> dict:
    """Return local Unbrowse node and optional GSC configuration."""
    env = load_env()
    node_url = (env.get("UNBROWSE_NODE") or env.get("UNBROWSE_URL") or DEFAULT_UNBROWSE_NODE).strip()
    creds = {
        "unbrowse_node": node_url,
        "unbrowse_agent_token": env.get("UNBROWSE_AGENT_TOKEN", "").strip(),
        "gsc_service_account_path": env.get("GSC_SERVICE_ACCOUNT_PATH", ""),
        "gsc_client_id": env.get("GSC_CLIENT_ID", ""),
        "gsc_client_secret": env.get("GSC_CLIENT_SECRET", ""),
        "gsc_refresh_token": env.get("GSC_REFRESH_TOKEN", ""),
    }
    creds["has_unbrowse"] = bool(node_url.startswith(("http://", "https://")))
    creds["has_gsc"] = bool(
        creds["gsc_service_account_path"]
        or (creds["gsc_client_id"] and creds["gsc_client_secret"])
    )
    return creds


def ensure_dirs():
    """Create output directories if they don't exist."""
    config = load_config()
    output_dir = Path(config["output_dir"]).expanduser()
    for subdir in ["research", "briefs", "pages", "rewrites"]:
        (output_dir / subdir).mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "research").mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "cache").mkdir(parents=True, exist_ok=True)


def check_setup() -> dict:
    """Return setup status summary."""
    creds = get_credentials()
    config = load_config()
    return {
        "runtime": "claude-code",
        "skill_dir": str(SKILL_DIR),
        "config_dir_exists": CONFIG_DIR.exists(),
        "env_file_exists": ENV_FILE.exists(),
        "unbrowse_node": creds["unbrowse_node"],
        "has_unbrowse": creds["has_unbrowse"],
        "has_gsc": creds["has_gsc"],
        "default_location": config["default_location"],
        "default_language": config["default_language"],
        "mode": "full" if creds["has_gsc"] else "unbrowse",
    }
