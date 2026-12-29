"""Optional bundled TaskBoard for RoomDeck (OFF by default).

Enable in ~/.config/roomdeck/config.json:
  {"taskboard": {"enabled": true}}
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .. import room

SCHEMA_VERSION = 1


def settings() -> dict[str, Any]:
    cfg = room.config().get("taskboard")
    return cfg if isinstance(cfg, dict) else {}


def is_enabled() -> bool:
    """OFF by default for both fresh installs and upgrades."""
    return settings().get("enabled") is True


def board_dir() -> Path:
    return room.state_dir() / "taskboard"


def db_path() -> Path:
    return board_dir() / "board.sqlite3"
