"""SQLite storage layer for the bundled RoomDeck TaskBoard."""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import sqlite3
import time
from typing import Any
import uuid
from urllib.parse import urlparse

from . import SCHEMA_VERSION, board_dir, db_path
from .state import VALID_MANUAL_STATUSES, compute_state, has_remaining_items


class BoardError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


class ConflictError(BoardError):
    def __init__(self, message: str = "version conflict"):
        super().__init__(message, status=409)


class SchemaVersionError(BoardError):
    def __init__(self, found: int, expected: int):
        super().__init__(
            f"taskboard database schema version {found} is newer than supported version {expected}",
            status=500,
        )


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _safe_url(raw: str | None) -> str:
    val = str(raw or "").strip()
    if not val:
        return ""
    parsed = urlparse(val)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise BoardError("links must use http:// or https://")
    return val


def _normalize_remaining(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, list):
        return [str(x).strip() for x in raw if str(x).strip()]
    if isinstance(raw, str):
        return [line.strip() for line in raw.splitlines() if line.strip()]
    raise BoardError("remaining must be a list of strings")


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def backup_db(src: Path | None = None, dest: Path | None = None) -> Path:
    source = src or db_path()
    if not source.is_file():
        raise BoardError("taskboard database does not exist yet", status=404)
    target = dest or (source.parent / "backups" / f"board-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}.sqlite3")
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    src_conn = sqlite3.connect(str(source), timeout=5.0)
    dst_conn = sqlite3.connect(str(target), timeout=5.0)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()
    os.chmod(target, 0o600)
    return target


def _init_schema(conn: sqlite3.Connection, path: Path) -> None:
    current = int(conn.execute("PRAGMA user_version").fetchone()[0])
    if current > SCHEMA_VERSION:
        raise SchemaVersionError(current, SCHEMA_VERSION)
    if 0 < current < SCHEMA_VERSION:
        backup_db(path)
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS projects (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            work_dir TEXT NOT NULL DEFAULT '',
            archived INTEGER NOT NULL DEFAULT 0,
            version INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS tasks (
            id TEXT PRIMARY KEY,
            project_id TEXT REFERENCES projects(id) ON DELETE SET NULL,
            parent_id TEXT REFERENCES tasks(id) ON DELETE SET NULL,
            title TEXT NOT NULL,
            body TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'open',
            priority INTEGER NOT NULL DEFAULT 2,
            waiting_on TEXT NOT NULL DEFAULT '',
            done_criteria TEXT NOT NULL DEFAULT '',
            remaining_json TEXT NOT NULL DEFAULT '[]',
            work_dir TEXT NOT NULL DEFAULT '',
            link_url TEXT NOT NULL DEFAULT '',
            room_name TEXT NOT NULL DEFAULT '',
            version INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_tasks_project ON tasks(project_id);
        CREATE INDEX IF NOT EXISTS idx_tasks_parent ON tasks(parent_id);

        CREATE TABLE IF NOT EXISTS notes (
            id TEXT PRIMARY KEY,
            task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
            body TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_notes_task ON notes(task_id);

        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_type TEXT NOT NULL,
            entity_id TEXT NOT NULL,
            action TEXT NOT NULL,
            detail_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL
        );
        """
    )
    if current < SCHEMA_VERSION:
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        conn.commit()


@contextmanager
def connect(path: Path | None = None, *, create: bool = True):
    target = path or db_path()
    if not create and not target.is_file():
        raise BoardError("taskboard database not initialized", status=404)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(target.parent, 0o700)
    conn = sqlite3.connect(str(target), timeout=5.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")
        conn.execute("PRAGMA journal_mode = WAL")
        _init_schema(conn, target)
        if target.is_file():
            os.chmod(target, 0o600)
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _log_event(conn: sqlite3.Connection, entity_type: str, entity_id: str, action: str, detail: dict[str, Any] | None = None) -> None:
    conn.execute(
        "INSERT INTO events (entity_type, entity_id, action, detail_json, created_at) VALUES (?, ?, ?, ?, ?)",
        (entity_type, entity_id, action, json.dumps(detail or {}, ensure_ascii=True), _now_iso()),
    )


def _row_to_project(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "description": row["description"],
        "work_dir": row["work_dir"],
        "archived": bool(row["archived"]),
        "version": row["version"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _row_to_task(row: sqlite3.Row) -> dict[str, Any]:
    try:
        remaining = json.loads(row["remaining_json"] or "[]")
        if not isinstance(remaining, list):
            remaining = []
    except ValueError:
        remaining = []
    return {
        "id": row["id"],
        "project_id": row["project_id"] or "",
        "parent_id": row["parent_id"] or "",
        "title": row["title"],
        "body": row["body"],
        "status": row["status"],
        "priority": row["priority"],
        "waiting_on": row["waiting_on"],
        "done_criteria": row["done_criteria"],
        "remaining": remaining,
        "work_dir": row["work_dir"],
        "link_url": row["link_url"],
        "room_name": row["room_name"],
        "version": row["version"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def create_project(name: str, *, description: str = "", work_dir: str = "", path: Path | None = None) -> dict[str, Any]:
    clean_name = str(name or "").strip()
    if not clean_name:
        raise BoardError("project name is required")
    pid = _new_id("proj")
    now = _now_iso()
    with connect(path) as conn:
        conn.execute(
            "INSERT INTO projects (id, name, description, work_dir, archived, version, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, 0, 1, ?, ?)",
            (pid, clean_name[:120], str(description or "").strip(), str(work_dir or "").strip(), now, now),
        )
        _log_event(conn, "project", pid, "create", {"name": clean_name[:120]})
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (pid,)).fetchone()
        return _row_to_project(row)


def list_projects(*, include_archived: bool = False, path: Path | None = None) -> list[dict[str, Any]]:
    target = path or db_path()
    if not target.is_file():
        return []
    with connect(target, create=False) as conn:
        if include_archived:
            rows = conn.execute("SELECT * FROM projects ORDER BY updated_at DESC").fetchall()
        else:
            rows = conn.execute("SELECT * FROM projects WHERE archived = 0 ORDER BY updated_at DESC").fetchall()
        return [_row_to_project(r) for r in rows]


def create_task(
    title: str,
    *,
    project_id: str | None = None,
    parent_id: str | None = None,
    body: str = "",
    status: str = "open",
    priority: int = 2,
    waiting_on: str = "",
    done_criteria: str = "",
    remaining: Any = None,
    work_dir: str = "",
    link_url: str = "",
    room_name: str = "",
    path: Path | None = None,
) -> dict[str, Any]:
    clean_title = str(title or "").strip()
    if not clean_title:
        raise BoardError("task title is required")
    st = str(status or "open").strip().lower()
    if st not in VALID_MANUAL_STATUSES:
        raise BoardError(f"invalid status: {st}")
    rem_list = _normalize_remaining(remaining)
    if st == "done" and rem_list:
        raise BoardError("cannot mark task done while remaining items exist")
    url = _safe_url(link_url)
    tid = _new_id("task")
    now = _now_iso()
    prio = max(0, min(4, int(priority)))
    with connect(path) as conn:
        if project_id:
            if not conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone():
                raise BoardError("project not found", status=404)
        if parent_id:
            if not conn.execute("SELECT 1 FROM tasks WHERE id = ?", (parent_id,)).fetchone():
                raise BoardError("parent task not found", status=404)
        conn.execute(
            "INSERT INTO tasks (id, project_id, parent_id, title, body, status, priority, waiting_on, "
            "done_criteria, remaining_json, work_dir, link_url, room_name, version, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)",
            (
                tid,
                project_id or None,
                parent_id or None,
                clean_title[:200],
                str(body or ""),
                st,
                prio,
                str(waiting_on or "").strip(),
                str(done_criteria or "").strip(),
                json.dumps(rem_list, ensure_ascii=True),
                str(work_dir or "").strip(),
                url,
                str(room_name or "").strip(),
                now,
                now,
            ),
        )
        _log_event(conn, "task", tid, "create", {"title": clean_title[:200], "status": st})
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (tid,)).fetchone()
        return _row_to_task(row)


def get_task(task_id: str, *, path: Path | None = None) -> dict[str, Any]:
    with connect(path, create=False) as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            raise BoardError("task not found", status=404)
        task = _row_to_task(row)
        notes = conn.execute("SELECT id, task_id, body, created_at FROM notes WHERE task_id = ? ORDER BY created_at ASC", (task_id,)).fetchall()
        task["notes"] = [dict(n) for n in notes]
        return task


def list_tasks(
    *,
    project_id: str | None = None,
    include_done: bool = True,
    rooms_by_name: dict[str, dict[str, Any]] | None = None,
    linked_rooms_by_task: dict[str, list[dict[str, Any]]] | None = None,
    asks_by_task: dict[str, list[dict[str, Any]]] | None = None,
    jobs_by_task: dict[str, dict[str, Any]] | None = None,
    path: Path | None = None,
) -> list[dict[str, Any]]:
    target = path or db_path()
    if not target.is_file():
        return []
    with connect(target, create=False) as conn:
        if project_id:
            rows = conn.execute("SELECT * FROM tasks WHERE project_id = ? ORDER BY updated_at DESC", (project_id,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM tasks ORDER BY updated_at DESC").fetchall()
        out = []
        r_map = rooms_by_name or {}
        a_map = asks_by_task or {}
        j_map = jobs_by_task or {}
        for row in rows:
            t = _row_to_task(row)
            if linked_rooms_by_task is not None:
                linked = list(linked_rooms_by_task.get(t["id"], []))
            else:
                linked = [r_map[t["room_name"]]] if t["room_name"] and t["room_name"] in r_map else []
            st = compute_state(t, linked_rooms=linked, open_asks=a_map.get(t["id"], []), job_info=j_map.get(t["id"]))
            t["computed_state"] = st["state"]
            t["state_label"] = st["label"]
            t["state_reasons"] = st["reasons"]
            if not include_done and t["computed_state"] == "done":
                continue
            out.append(t)
        return out


def update_task(
    task_id: str,
    fields: dict[str, Any],
    *,
    expected_version: int | None = None,
    path: Path | None = None,
) -> dict[str, Any]:
    with connect(path, create=False) as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            raise BoardError("task not found", status=404)
        cur = _row_to_task(row)
        if expected_version is not None and int(expected_version) != int(cur["version"]):
            raise ConflictError(f"expected version {expected_version}, current version is {cur['version']}")
        allowed = {
            "title": str,
            "body": str,
            "status": str,
            "priority": int,
            "waiting_on": str,
            "done_criteria": str,
            "work_dir": str,
            "link_url": str,
            "room_name": str,
            "project_id": str,
            "parent_id": str,
        }
        updates: dict[str, Any] = {}
        for k, conv in allowed.items():
            if k in fields:
                val = fields[k]
                if k in ("project_id", "parent_id") and not val:
                    updates[k] = None
                elif k == "link_url":
                    updates[k] = _safe_url(val)
                elif k == "status":
                    st = str(val or "open").strip().lower()
                    if st not in VALID_MANUAL_STATUSES:
                        raise BoardError(f"invalid status: {st}")
                    updates[k] = st
                elif k == "priority":
                    updates[k] = max(0, min(4, int(val)))
                elif k == "title":
                    clean = str(val or "").strip()
                    if not clean:
                        raise BoardError("task title is required")
                    updates[k] = clean[:200]
                else:
                    updates[k] = conv(val or "").strip() if k != "body" else str(val or "")
        if "remaining" in fields:
            updates["remaining_json"] = json.dumps(_normalize_remaining(fields["remaining"]), ensure_ascii=True)
        if updates.get("parent_id") == task_id:
            raise BoardError("task cannot be its own parent")

        next_status = updates.get("status", cur["status"])
        next_rem = json.loads(updates["remaining_json"]) if "remaining_json" in updates else cur["remaining"]
        if next_status == "done" and has_remaining_items({"remaining": next_rem}):
            raise BoardError("cannot mark task done while remaining items exist")

        if not updates:
            return cur
        now = _now_iso()
        updates["updated_at"] = now
        updates["version"] = int(cur["version"]) + 1
        set_clause = ", ".join(f"{col} = ?" for col in updates)
        params = list(updates.values()) + [task_id, int(cur["version"])]
        cursor = conn.execute(f"UPDATE tasks SET {set_clause} WHERE id = ? AND version = ?", params)
        if cursor.rowcount != 1:
            raise ConflictError("concurrent update detected")
        _log_event(conn, "task", task_id, "update", {"fields": sorted(updates.keys())})
        after = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return _row_to_task(after)


def add_note(task_id: str, body: str, *, path: Path | None = None) -> dict[str, Any]:
    clean = str(body or "").strip()
    if not clean:
        raise BoardError("note body is required")
    nid = _new_id("note")
    now = _now_iso()
    with connect(path, create=False) as conn:
        if not conn.execute("SELECT 1 FROM tasks WHERE id = ?", (task_id,)).fetchone():
            raise BoardError("task not found", status=404)
        conn.execute("INSERT INTO notes (id, task_id, body, created_at) VALUES (?, ?, ?, ?)", (nid, task_id, clean, now))
        _log_event(conn, "task", task_id, "note", {"note_id": nid})
        return {"id": nid, "task_id": task_id, "body": clean, "created_at": now}


def list_events(entity_id: str | None = None, *, limit: int = 50, path: Path | None = None) -> list[dict[str, Any]]:
    target = path or db_path()
    if not target.is_file():
        return []
    with connect(target, create=False) as conn:
        if entity_id:
            rows = conn.execute(
                "SELECT * FROM events WHERE entity_id = ? ORDER BY id DESC LIMIT ?",
                (entity_id, int(limit)),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT ?", (int(limit),)).fetchall()
        return [
            {
                "id": r["id"],
                "entity_type": r["entity_type"],
                "entity_id": r["entity_id"],
                "action": r["action"],
                "detail": json.loads(r["detail_json"] or "{}"),
                "created_at": r["created_at"],
            }
            for r in rows
        ]
