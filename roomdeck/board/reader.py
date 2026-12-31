"""Strict read-only TaskBoard reader for Foundry.

Never creates directories/files, never modifies journal mode or file permissions,
and executes SELECT statements only under PRAGMA query_only = ON.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import quote

from . import SCHEMA_VERSION, db_path, is_enabled

_REQUIRED_TABLES = ("projects", "tasks")
_DONE_DAYS = 14
_DONE_CAP = 30


def _parse_remaining(raw: Any) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        return [str(x).strip() for x in parsed if str(x).strip()] if isinstance(parsed, list) else []
    except (TypeError, ValueError):
        return []


def _parse_iso(value: str) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        norm = text[:-1] + "+00:00" if text.endswith("Z") else text
        dt = datetime.fromisoformat(norm)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _done_estimate_from_events(
    events_by_task: dict[str, list[tuple[str, dict[str, Any]]]],
    task_id: str,
    raw_done_at: str,
    updated_at: str,
) -> tuple[str, bool]:
    rows = events_by_task.get(task_id, [])
    if raw_done_at:
        for created, detail in rows:
            if created <= raw_done_at:
                break
            fields = detail.get("fields")
            if isinstance(fields, list) and "status" in fields and "from" not in detail and "to" not in detail:
                return created or updated_at, True
        return raw_done_at, False
    for created, detail in rows:
        fields = detail.get("fields")
        if isinstance(fields, list) and "status" in fields:
            return created or updated_at, True
    return updated_at, True


def read_board(*, path: Path | None = None, enabled: bool | None = None, now: datetime | None = None) -> dict[str, Any]:
    """Return {status: 'off'|'ok'|'error', projects, tasks, done, done_counts}."""
    is_on = is_enabled() if enabled is None else bool(enabled)
    if not is_on:
        return {"status": "off", "projects": [], "tasks": [], "done": [], "done_counts": {}}
    target = path or db_path()
    if not target.is_file():
        return {"status": "ok", "projects": [], "tasks": [], "done": [], "done_counts": {}}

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
            return {"status": "error", "projects": [], "tasks": [], "done": [], "done_counts": {}}

        tables = {
            str(r[0])
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        if not all(name in tables for name in _REQUIRED_TABLES):
            return {"status": "error", "projects": [], "tasks": [], "done": [], "done_counts": {}}

        proj_rows = conn.execute(
            "SELECT id, name, archived FROM projects WHERE archived = 0 ORDER BY updated_at DESC"
        ).fetchall()
        projects = [
            {"id": str(r["id"]), "name": str(r["name"]), "archived": bool(r["archived"])}
            for r in proj_rows
        ]

        dates: dict[str, tuple[str, str]] = {}
        if "task_dates" in tables:
            for dr in conn.execute("SELECT task_id, due_date, done_at FROM task_dates").fetchall():
                dates[str(dr["task_id"])] = (str(dr["due_date"] or ""), str(dr["done_at"] or ""))

        events_by_task: dict[str, list[tuple[str, dict[str, Any]]]] = {}
        if "events" in tables:
            for er in conn.execute(
                "SELECT entity_id, detail_json, created_at FROM events "
                "WHERE entity_type = 'task' AND action = 'update' ORDER BY id DESC"
            ).fetchall():
                eid = str(er["entity_id"] or "")
                if not eid:
                    continue
                bucket = events_by_task.setdefault(eid, [])
                if len(bucket) >= 100:
                    continue
                try:
                    detail = json.loads(er["detail_json"] or "{}")
                except ValueError:
                    detail = {}
                if isinstance(detail, dict):
                    bucket.append((str(er["created_at"] or ""), detail))

        task_rows = conn.execute(
            "SELECT id, project_id, title, status, waiting_on, remaining_json, room_name, created_at, updated_at FROM tasks"
        ).fetchall()
        tasks: list[dict[str, Any]] = []
        done_all: list[dict[str, Any]] = []
        done_counts: dict[str, int] = {}
        cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=_DONE_DAYS)

        for r in task_rows:
            tid = str(r["id"])
            pid = str(r["project_id"] or "")
            rem = _parse_remaining(r["remaining_json"])
            status = str(r["status"] or "open").strip().lower()
            due_date, raw_done_at = dates.get(tid, ("", ""))
            updated_at = str(r["updated_at"] or "")
            if status == "done" and not rem:
                done_counts[pid] = done_counts.get(pid, 0) + 1
                done_at, estimated = _done_estimate_from_events(events_by_task, tid, raw_done_at, updated_at)
                done_all.append(
                    {
                        "id": tid,
                        "project_id": pid,
                        "title": str(r["title"] or ""),
                        "done_at": done_at,
                        "estimated": estimated,
                    }
                )
                continue
            tasks.append(
                {
                    "id": tid,
                    "project_id": pid,
                    "title": str(r["title"] or ""),
                    "status": status,
                    "waiting_on": str(r["waiting_on"] or ""),
                    "remaining": rem,
                    "room_name": str(r["room_name"] or ""),
                    "due_date": due_date,
                    "created_at": str(r["created_at"] or ""),
                    "updated_at": updated_at,
                }
            )

        done_all.sort(key=lambda item: item["done_at"], reverse=True)
        recent_done: list[dict[str, Any]] = []
        for item in done_all:
            dt = _parse_iso(item["done_at"])
            if dt is not None and dt < cutoff:
                continue
            recent_done.append(item)
            if len(recent_done) >= _DONE_CAP:
                break

        return {
            "status": "ok",
            "projects": projects,
            "tasks": tasks,
            "done": recent_done,
            "done_counts": done_counts,
        }
    except (sqlite3.Error, OSError, ValueError):
        return {"status": "error", "projects": [], "tasks": [], "done": [], "done_counts": {}}
    finally:
        if conn is not None:
            try:
                conn.close()
            except sqlite3.Error:
                pass
