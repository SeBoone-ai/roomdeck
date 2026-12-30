"""Strict read-only TaskBoard reader for Foundry.

Never creates directories/files, never modifies journal mode or file permissions,
and executes SELECT statements only under PRAGMA query_only = ON.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import quote

from . import SCHEMA_VERSION, db_path, is_enabled

_REQUIRED_TABLES = ("projects", "tasks")


def _parse_remaining(raw: Any) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        return [str(x).strip() for x in parsed if str(x).strip()] if isinstance(parsed, list) else []
    except (TypeError, ValueError):
        return []


def read_board(*, path: Path | None = None, enabled: bool | None = None) -> dict[str, Any]:
    """Return {status: 'off'|'ok'|'error', projects: [...], tasks: [...]}."""
    is_on = is_enabled() if enabled is None else bool(enabled)
    if not is_on:
        return {"status": "off", "projects": [], "tasks": []}
    target = path or db_path()
    if not target.is_file():
        return {"status": "ok", "projects": [], "tasks": []}

    uri = f"file:{quote(str(target.resolve()))}?mode=ro"
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(uri, uri=True, timeout=1.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only = ON")
        conn.execute("PRAGMA busy_timeout = 1000")
        ver_row = conn.execute("PRAGMA user_version").fetchone()
        version = int(ver_row[0]) if ver_row is not None else -1
        if version != SCHEMA_VERSION:
            return {"status": "error", "projects": [], "tasks": []}

        tables = {
            str(r[0])
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        if not all(name in tables for name in _REQUIRED_TABLES):
            return {"status": "error", "projects": [], "tasks": []}

        proj_rows = conn.execute(
            "SELECT id, name, archived FROM projects WHERE archived = 0 ORDER BY updated_at DESC"
        ).fetchall()
        projects = [
            {"id": str(r["id"]), "name": str(r["name"]), "archived": bool(r["archived"])}
            for r in proj_rows
        ]

        task_rows = conn.execute(
            "SELECT id, project_id, title, status, remaining_json, room_name, updated_at FROM tasks"
        ).fetchall()
        tasks: list[dict[str, Any]] = []
        for r in task_rows:
            rem = _parse_remaining(r["remaining_json"])
            status = str(r["status"] or "open").strip().lower()
            if status == "done" and not rem:
                continue
            tasks.append(
                {
                    "id": str(r["id"]),
                    "project_id": str(r["project_id"] or ""),
                    "title": str(r["title"] or ""),
                    "status": status,
                    "remaining": rem,
                    "room_name": str(r["room_name"] or ""),
                    "updated_at": str(r["updated_at"] or ""),
                }
            )
        return {"status": "ok", "projects": projects, "tasks": tasks}
    except (sqlite3.Error, OSError, ValueError):
        return {"status": "error", "projects": [], "tasks": []}
    finally:
        if conn is not None:
            try:
                conn.close()
            except sqlite3.Error:
                pass
