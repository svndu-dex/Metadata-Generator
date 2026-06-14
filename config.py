"""Simple application config loader/saver."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

CONFIG_FILE = Path(__file__).with_name("config.json")


def load_config() -> dict[str, Any]:
    """Load saved config from disk, returning an empty dict if missing or invalid."""
    try:
        if CONFIG_FILE.exists():
            return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        pass
    return {}


def save_config(config: dict[str, Any]) -> None:
    """Save the current config to disk."""
    CONFIG_FILE.write_text(json.dumps(config, indent=2), encoding="utf-8")
