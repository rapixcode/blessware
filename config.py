"""
Configuration module for Blessware.
Loads config.json for persistent settings and .env for secrets.
"""
import json
import os
import sys
import warnings
from pathlib import Path
from typing import Dict, Optional

from dotenv import load_dotenv

# ── Paths ──────────────────────────────────────────────────────────────────
PROJECT_DIR = Path(__file__).parent.resolve()
CONFIG_FILE = PROJECT_DIR / "config.json"
DATA_DIR = PROJECT_DIR / "source"

DATA_DIR.mkdir(exist_ok=True)

# ── Load .env ──────────────────────────────────────────────────────────────
dotenv_path = PROJECT_DIR / ".env"
if dotenv_path.exists():
    load_dotenv(dotenv_path)
else:
    warnings.warn(".env file not found — the application will fail at first use of a secret (INSECURE!)")

# ── Secrets (from .env only, no hardcoded fallbacks) ─────────────────────
def _require_env(key: str) -> str:
    """Return the env value or raise — no fallback to hardcoded defaults."""
    value = os.getenv(key)
    if value is None:
        raise RuntimeError(
            f"Missing required environment variable: {key}. "
            f"Add it to the .env file."
        )
    return value


SUPABASE_URL = _require_env("SUPABASE_URL")
SUPABASE_KEY = _require_env("SUPABASE_KEY")
BOT2_TOKEN = _require_env("BOT2_TOKEN")
ADMIN_CHAT_ID = int(_require_env("ADMIN_CHAT_ID"))
BLESSWARE_DEBUG = os.getenv("BLESSWARE_DEBUG", "false").lower() == "true"

# ── Remote URLs ────────────────────────────────────────────────────────────
VERSION_URL = _require_env("VERSION_URL")
UPDATE_URL = _require_env("UPDATE_URL")

# ── Default config template ────────────────────────────────────────────────
DEFAULT_CONFIG: Dict = {
    "version": "3.0.2",
    "allowed_chat_id": None,
    "rage_mp_path": None,
    "is_authorized": False,
    "connection_type": 1,
    "data_files": {
        "token": str(DATA_DIR / "token.json"),
        "password": str(DATA_DIR / "pass.json"),
        "server": str(DATA_DIR / "server.json"),
        "coords": str(DATA_DIR / "coords.json"),
    },
}

# ── Config loading / saving ────────────────────────────────────────────────
_config: Optional[Dict] = None


def load_config() -> Dict:
    """Load config from JSON file, creating with defaults if missing/corrupt."""
    global _config
    try:
        with CONFIG_FILE.open("r", encoding="utf-8") as f:
            _config = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        with CONFIG_FILE.open("w", encoding="utf-8") as f:
            json.dump(DEFAULT_CONFIG, f, indent=4)
        _config = dict(DEFAULT_CONFIG)
    return _config


def save_config(config: Dict) -> None:
    """
    Persist config to disk only when it has actually changed.
    Uses plain dict equality — no need for DeepDiff.
    """
    global _config
    if _config == config:
        return
    try:
        with CONFIG_FILE.open("w", encoding="utf-8") as f:
            json.dump(config, f, indent=4)
        _config = config.copy()
    except Exception as e:
        print(f"Ошибка сохранения конфигурации: {e}", file=sys.stderr)


def get_config() -> Dict:
    """Return the current live config dict, loading on first access."""
    global _config
    if _config is None:
        return load_config()
    return _config


# ── Data-file helpers ──────────────────────────────────────────────────────
def load_json(file_path: str, default: Optional[Dict] = None) -> Dict:
    """Load a JSON data file, returning *default* on failure."""
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError) as e:
        return default or {}


def save_json(file_path: str, data: Dict) -> None:
    """Write a dict to a JSON data file."""
    try:
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
    except Exception as e:
        print(f"Ошибка сохранения {file_path}: {e}", file=sys.stderr)


def get_config_value(key: str, prompt: str) -> str:
    """
    Retrieve a user-specific value (token, password, server) from its JSON
    data file.  Prompts the user if not yet stored.
    """
    file_path = get_config()["data_files"][key]
    data = load_json(file_path)
    value = data.get(key)
    if not value:
        print(prompt, end="")
        value = input()
        save_json(file_path, {key: value})
    return value
