"""HTTP request handlers for the bundled RoomDeck TaskBoard."""
from __future__ import annotations

import subprocess
from typing import Any, Callable

from .. import ask_store, room, topics
from . import artifacts, is_enabled, links, metrics, state, store


def _live_rooms_map(
    effective_action_fn: Callable[[str], dict[str, Any] | None] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    try:
        items = room.sessions()
    except (room.RoomError, OSError, subprocess.TimeoutExpired):
        return [], {}
    out: list[dict[str, Any]] = []
    by_name: dict[str, dict[str, Any]] = {}
    for row in items:
        if not isinstance(row, dict) or not row.get("name"):
            continue
        name = str(row["name"])
        try:
            r_state = room.classify(name)
        except (room.RoomError, OSError, subprocess.TimeoutExpired):
            r_state = "unknown"
        try:
            client = room.kind_of(name)
        except (room.RoomError, OSError, subprocess.TimeoutExpired):
            client = ""
        pending = None
        if effective_action_fn is not None:
            try:
                pending = effective_action_fn(name)
            except (room.RoomError, OSError, subprocess.TimeoutExpired):
                pending = None
        enriched = dict(
            row,
            client=client,
            state=r_state,
            pendingAction=pending,
            dir=row.get("cwd") or "",
            ref=row.get("ref") or room.room_ref(row.get("id") or ""),
        )
        out.append(enriched)
        by_name[name] = enriched
    return out, by_name


def _asks_by_task(
    jobs: dict[str, Any] | None = None,
    tasks: list[dict[str, Any]] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    try:
        raw = ask_store.read_raw_asks()
    except (OSError, ValueError):
        return out
    known_tasks = tasks if tasks is not None else store.list_tasks(include_done=True)
    for item in raw:
        if not isinstance(item, dict):
            continue
        raw_key = str(item.get("source_task_id") or item.get("board_task") or "").strip()
        if not raw_key:
            continue
        tid = links.task_of(raw_key, jobs, known_tasks) if jobs is not None else raw_key
        if not tid and item.get("board_task"):
            tid = links.task_of(str(item.get("board_task") or ""), jobs, known_tasks)
        if not tid:
            tid = raw_key
        norm = ask_store.normalize(item)
        if not norm:
            continue
        out.setdefault(tid, []).append(norm)
    return out


def _read_jobs() -> dict[str, Any]:
    try:
        jobs = topics.read_json(topics.folder() / "traffic", {})
    except (OSError, ValueError):
        return {}
    return jobs if isinstance(jobs, dict) else {}


def _jobs_by_task(
    jobs: dict[str, Any] | None = None,
    tasks: list[dict[str, Any]] | None = None,
) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    src = jobs if jobs is not None else _read_jobs()
    if tasks is not None:
        for t in tasks:
            tid = str(t.get("id") or "").strip()
            if not tid:
                continue
            matched = links.jobs_of_task(tid, src, include_held=True)
            if not matched:
                continue
            all_held = all(j.get("state") == "hold" for _k, j in matched)
            out[tid] = {"state": "hold" if all_held else "live", "count": len(matched)}
        return out
    for key, job in src.items():
        if not isinstance(job, dict):
            continue
        bt = str(job.get("board_task") or key).strip()
        if bt:
            out[bt] = job
    return out


def _format_live_rooms(linked_rows: list[dict[str, Any]]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for r in linked_rows:
        name = str(r.get("name") or "").strip()
        if not name:
            continue
        ref = str(r.get("ref") or room.room_ref(r.get("id") or ""))
        out.append({"name": name, "ref": ref})
    return out


def build_state_payload_with_rooms(
    rooms_list: list[dict[str, Any]],
    project_id: str | None = None,
    include_done: bool = True,
) -> dict[str, Any]:
    jobs = _read_jobs()
    all_tasks = store.list_tasks(include_done=True)
    asks_map = _asks_by_task(jobs, all_tasks)
    jobs_map = _jobs_by_task(jobs, all_tasks)
    projects = store.list_projects()
    projects_by_id = {p["id"]: p for p in projects}
    # Resolve links across all open tasks before any project filter so job-linked tasks stay consistent.
    all_open = [t for t in all_tasks if str(t.get("status") or "").lower() != "done" or t.get("remaining")]
    room_links = links.resolve_room_links(rooms_list, jobs, all_open, projects_by_id)
    linked_by_task = links.rooms_by_task(rooms_list, room_links)

    tasks = store.list_tasks(
        project_id=project_id or None,
        include_done=include_done,
        linked_rooms_by_task=linked_by_task,
        asks_by_task=asks_map,
        jobs_by_task=jobs_map,
    )
    for t in tasks:
        t["asks"] = asks_map.get(t["id"], [])
        t["live_rooms"] = _format_live_rooms(linked_by_task.get(t["id"], []))
        t["after"] = links.after_tasks(t["id"], jobs, all_tasks)
    tasks.sort(key=state.sort_key)
    return {
        "enabled": True,
        "projects": projects,
        "tasks": tasks,
        "rooms": [
            {
                "name": r.get("name"),
                "ref": r.get("ref") or room.room_ref(r.get("id") or ""),
                "label": r.get("label") or "",
                "client": r.get("client") or "",
                "state": r.get("state") or "unknown",
                "dir": r.get("dir") or r.get("cwd") or "",
            }
            for r in rooms_list
            if isinstance(r, dict) and r.get("name")
        ],
        "events": store.list_events(limit=30),
    }


def build_state_payload(
    project_id: str | None = None,
    include_done: bool = True,
    *,
    effective_action_fn: Callable[[str], dict[str, Any] | None] | None = None,
) -> dict[str, Any]:
    rooms_list, _ = _live_rooms_map(effective_action_fn=effective_action_fn)
    return build_state_payload_with_rooms(rooms_list, project_id=project_id, include_done=include_done)


def handle_get(
    path: str,
    query: dict[str, str],
    *,
    effective_action_fn: Callable[[str], dict[str, Any] | None] | None = None,
) -> tuple[int, dict[str, Any]]:
    if not is_enabled():
        return 404, {"error": "taskboard is disabled"}
    try:
        if path == "/api/board/state":
            inc_done = query.get("include_done", "1") != "0"
            return 200, build_state_payload(
                query.get("project_id") or None,
                include_done=inc_done,
                effective_action_fn=effective_action_fn,
            )
        if path == "/api/board/metrics":
            payload = build_state_payload(
                query.get("project_id") or None,
                include_done=True,
                effective_action_fn=effective_action_fn,
            )
            return 200, metrics.compute_metrics(payload.get("projects") or [], payload.get("tasks") or [])
        if path == "/api/board/artifacts":
            raw_days = str(query.get("days") or "14").strip()
            try:
                days = int(raw_days)
            except ValueError:
                return 400, {"error": "days must be 14 or 30"}
            if days not in (14, 30):
                return 400, {"error": "days must be 14 or 30"}
            projects = store.list_projects()
            tasks = store.list_tasks(project_id=query.get("project_id") or None, include_done=True)
            return 200, artifacts.collect_artifacts(projects, tasks, days=days)
        if path == "/api/board/task":
            tid = str(query.get("id") or "").strip()
            if not tid:
                return 400, {"error": "missing id"}
            task = store.get_task(tid)
            rooms_list, _ = _live_rooms_map(effective_action_fn=effective_action_fn)
            jobs = _read_jobs()
            all_tasks = store.list_tasks(include_done=True)
            asks_map = _asks_by_task(jobs, all_tasks)
            jobs_map = _jobs_by_task(jobs, all_tasks)
            projects = store.list_projects()
            projects_by_id = {p["id"]: p for p in projects}
            all_open = [t for t in all_tasks if str(t.get("status") or "").lower() != "done" or t.get("remaining")]
            room_links = links.resolve_room_links(rooms_list, jobs, all_open, projects_by_id)
            linked_by_task = links.rooms_by_task(rooms_list, room_links)
            linked = linked_by_task.get(tid, [])
            st = state.compute_state(task, linked_rooms=linked, open_asks=asks_map.get(tid, []), job_info=jobs_map.get(tid))
            task["computed_state"] = st["state"]
            task["state_label"] = st["label"]
            task["state_reasons"] = st["reasons"]
            task["asks"] = asks_map.get(tid, [])
            task["live_rooms"] = _format_live_rooms(linked)
            task["after"] = links.after_tasks(tid, jobs, all_tasks)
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
                due_date=str(body.get("due_date") or ""),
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
