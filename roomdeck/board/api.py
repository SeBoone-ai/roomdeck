"""HTTP request handlers for the bundled RoomDeck TaskBoard."""
from __future__ import annotations

from typing import Any

from .. import ask_store, room, topics
from . import is_enabled, state, store


def _live_rooms_map() -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    try:
        items = room.list_rooms(all_sessions=False)
    except Exception:  # noqa: BLE001
        return [], {}
    by_name: dict[str, dict[str, Any]] = {}
    for r in items:
        if isinstance(r, dict) and r.get("name"):
            by_name[str(r["name"])] = r
    return items, by_name


def _asks_by_task() -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    try:
        raw = ask_store.read_raw_asks()
    except Exception:  # noqa: BLE001
        return out
    for item in raw:
        if not isinstance(item, dict):
            continue
        tid = str(item.get("source_task_id") or item.get("board_task") or "").strip()
        if not tid:
            continue
        norm = ask_store.normalize(item)
        if not norm:
            continue
        out.setdefault(tid, []).append(norm)
    return out


def _jobs_by_task() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    try:
        jobs = topics.read_json(topics.folder() / "traffic", {})
    except Exception:  # noqa: BLE001
        return out
    if not isinstance(jobs, dict):
        return out
    for key, job in jobs.items():
        if not isinstance(job, dict):
            continue
        bt = str(job.get("board_task") or key).strip()
        if bt:
            out[bt] = job
    return out


def build_state_payload(project_id: str | None = None, include_done: bool = True) -> dict[str, Any]:
    rooms_list, rooms_map = _live_rooms_map()
    asks_map = _asks_by_task()
    jobs_map = _jobs_by_task()
    projects = store.list_projects()
    tasks = store.list_tasks(
        project_id=project_id or None,
        include_done=include_done,
        rooms_by_name=rooms_map,
        asks_by_task=asks_map,
        jobs_by_task=jobs_map,
    )
    for t in tasks:
        t["asks"] = asks_map.get(t["id"], [])
    tasks.sort(key=state.sort_key)
    return {
        "enabled": True,
        "projects": projects,
        "tasks": tasks,
        "rooms": [
            {
                "name": r.get("name"),
                "label": r.get("label") or "",
                "client": r.get("client") or "",
                "state": r.get("state") or "unknown",
                "dir": r.get("dir") or "",
            }
            for r in rooms_list
            if isinstance(r, dict) and r.get("name")
        ],
        "events": store.list_events(limit=30),
    }


def handle_get(path: str, query: dict[str, str]) -> tuple[int, dict[str, Any]]:
    if not is_enabled():
        return 404, {"error": "taskboard is disabled"}
    try:
        if path == "/api/board/state":
            inc_done = query.get("include_done", "1") != "0"
            return 200, build_state_payload(query.get("project_id") or None, include_done=inc_done)
        if path == "/api/board/task":
            tid = str(query.get("id") or "").strip()
            if not tid:
                return 400, {"error": "missing id"}
            task = store.get_task(tid)
            _, rooms_map = _live_rooms_map()
            asks_map = _asks_by_task()
            jobs_map = _jobs_by_task()
            linked = [rooms_map[task["room_name"]]] if task["room_name"] and task["room_name"] in rooms_map else []
            st = state.compute_state(task, linked_rooms=linked, open_asks=asks_map.get(tid, []), job_info=jobs_map.get(tid))
            task["computed_state"] = st["state"]
            task["state_label"] = st["label"]
            task["state_reasons"] = st["reasons"]
            task["asks"] = asks_map.get(tid, [])
            task["events"] = store.list_events(tid, limit=30)
            return 200, {"task": task}
        return 404, {"error": "not found"}
    except store.BoardError as exc:
        return exc.status, {"error": str(exc)}


def handle_post(path: str, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    if not is_enabled():
        return 404, {"error": "taskboard is disabled"}
    try:
        if path == "/api/board/projects":
            proj = store.create_project(
                str(body.get("name") or ""),
                description=str(body.get("description") or ""),
                work_dir=str(body.get("work_dir") or ""),
            )
            return 200, {"project": proj}
        if path == "/api/board/tasks":
            task = store.create_task(
                str(body.get("title") or ""),
                project_id=body.get("project_id") or None,
                parent_id=body.get("parent_id") or None,
                body=str(body.get("body") or ""),
                status=str(body.get("status") or "open"),
                priority=int(body.get("priority", 2)),
                waiting_on=str(body.get("waiting_on") or ""),
                done_criteria=str(body.get("done_criteria") or ""),
                remaining=body.get("remaining"),
                work_dir=str(body.get("work_dir") or ""),
                link_url=str(body.get("link_url") or ""),
                room_name=str(body.get("room_name") or ""),
            )
            return 200, {"task": task}
        if path == "/api/board/tasks/update":
            tid = str(body.get("id") or "").strip()
            if not tid:
                return 400, {"error": "missing id"}
            expected_version = body.get("expected_version")
            fields = {k: v for k, v in body.items() if k not in ("id", "expected_version")}
            task = store.update_task(
                tid,
                fields,
                expected_version=int(expected_version) if expected_version is not None else None,
            )
            return 200, {"task": task}
        if path == "/api/board/tasks/note":
            tid = str(body.get("id") or "").strip()
            note = store.add_note(tid, str(body.get("body") or ""))
            return 200, {"note": note}
        if path == "/api/board/backup":
            target = store.backup_db()
            return 200, {"backup": str(target)}
        return 404, {"error": "not found"}
    except (ValueError, TypeError) as exc:
        return 400, {"error": str(exc)}
    except store.BoardError as exc:
        return exc.status, {"error": str(exc)}
