"""Single room -> task -> project resolver shared by TaskBoard and Foundry."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def parse_epoch_seconds(value: Any) -> float | None:
    """Parse an epoch-seconds value or ISO-8601 UTC timestamp to float seconds."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) if value == value else None
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        pass
    try:
        normalized = text[:-1] + "+00:00" if text.endswith("Z") else text
        dt = datetime.fromisoformat(normalized)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except ValueError:
        return None


def _job_task_id(job_key: str, job: dict[str, Any]) -> str:
    explicit = str(job.get("board_task") or "").strip()
    if explicit:
        return explicit
    key = str(job_key or "").strip()
    return key if key.startswith("task_") else ""


def _task_id_set(tasks: Any) -> set[str]:
    if isinstance(tasks, dict):
        return {str(k).strip() for k in tasks.keys() if str(k).strip()}
    out: set[str] = set()
    for t in tasks or []:
        if isinstance(t, dict) and t.get("id"):
            out.add(str(t["id"]).strip())
        elif isinstance(t, str) and t.strip():
            out.add(t.strip())
    return out


def task_of(key: str, jobs: dict[str, Any] | None, tasks: Any) -> str:
    """Resolve a direct task id or job key (including released jobs) to a task id."""
    clean = str(key or "").strip()
    if not clean:
        return ""
    known = _task_id_set(tasks)
    if clean in known:
        return clean
    if isinstance(jobs, dict):
        job = jobs.get(clean)
        if isinstance(job, dict):
            tid = _job_task_id(clean, job)
            if tid and tid in known:
                return tid
    return ""


def jobs_of_task(
    task_id: str,
    jobs: dict[str, Any] | None,
    *,
    include_held: bool = True,
) -> list[tuple[str, dict[str, Any]]]:
    """Return all unreleased jobs (and optionally held jobs) belonging to a task."""
    tid = str(task_id or "").strip()
    if not tid or not isinstance(jobs, dict):
        return []
    out: list[tuple[str, dict[str, Any]]] = []
    for jkey, job in jobs.items():
        if not isinstance(job, dict):
            continue
        is_hold = job.get("state") == "hold"
        if job.get("released") and not (include_held and is_hold):
            continue
        if is_hold and not include_held:
            continue
        if _job_task_id(str(jkey), job) == tid:
            out.append((str(jkey), job))
    return out


def after_tasks(task_id: str, jobs: dict[str, Any] | None, tasks: Any) -> list[str]:
    """Return deduplicated predecessor task IDs from a task's jobs' `after` lists."""
    tid = str(task_id or "").strip()
    if not tid or not isinstance(jobs, dict):
        return []
    deps: list[str] = []
    seen: set[str] = set()
    for _jkey, job in jobs_of_task(tid, jobs, include_held=True):
        raw_after = job.get("after")
        if not isinstance(raw_after, (list, tuple)):
            continue
        for ref in raw_after:
            dep_tid = task_of(str(ref or ""), jobs, tasks)
            if dep_tid and dep_tid != tid and dep_tid not in seen:
                seen.add(dep_tid)
                deps.append(dep_tid)
    return deps


def resolve_room_links(
    live_rooms: list[dict[str, Any]],
    jobs: dict[str, Any] | None,
    open_tasks: list[dict[str, Any]],
    projects_by_id: dict[str, dict[str, Any]] | None = None,
) -> dict[str, dict[str, str]]:
    """Map live room name -> {task_id, project_id} without guessing.

    Rules:
    1. Unreleased job matching room name with at >= room.created:
       - If multiple valid jobs match one room -> standalone.
       - If the single valid job has no task -> standalone (step 3 skipped).
       - If task is unknown or points to an unknown project -> standalone.
    2. Otherwise, check open tasks whose room_name matches the room and whose
       updated_at >= room.created (dropping unreadable timestamps).
       - Exactly one surviving task (with valid project if set) -> linked.
    3. Everything else is standalone (omitted from the returned dict).
    """
    tasks_by_id: dict[str, dict[str, Any]] = {}
    tasks_by_room: dict[str, list[dict[str, Any]]] = {}
    for task in open_tasks or []:
        if not isinstance(task, dict):
            continue
        tid = str(task.get("id") or "").strip()
        if not tid:
            continue
        if str(task.get("status") or "").lower() == "done" and not task.get("remaining"):
            continue
        tasks_by_id[tid] = task
        rname = str(task.get("room_name") or "").strip()
        if rname:
            tasks_by_room.setdefault(rname, []).append(task)

    jobs_by_room: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    if isinstance(jobs, dict):
        for jkey, job in jobs.items():
            if not isinstance(job, dict):
                continue
            if job.get("released") or job.get("state") == "hold":
                continue
            jroom = str(job.get("room") or "").strip()
            if jroom:
                jobs_by_room.setdefault(jroom, []).append((str(jkey), job))

    resolved: dict[str, dict[str, str]] = {}
    for r in live_rooms or []:
        if not isinstance(r, dict):
            continue
        name = str(r.get("name") or "").strip()
        if not name:
            continue
        created_ts = parse_epoch_seconds(r.get("created"))
        if created_ts is None:
            continue

        valid_jobs: list[tuple[str, dict[str, Any]]] = []
        for jkey, job in jobs_by_room.get(name, []):
            job_ts = parse_epoch_seconds(job.get("at"))
            if job_ts is not None and job_ts >= created_ts:
                valid_jobs.append((jkey, job))

        if valid_jobs:
            if len(valid_jobs) != 1:
                continue
            jkey, job = valid_jobs[0]
            tid = _job_task_id(jkey, job)
            job_pid = str(job.get("project") or "").strip()
            task = tasks_by_id.get(tid) if tid else None
            if task:
                pid = str(task.get("project_id") or "").strip() or job_pid
                if pid and projects_by_id is not None and pid not in projects_by_id:
                    continue
                resolved[name] = {"task_id": tid, "project_id": pid, "job": jkey}
                continue
            if job_pid and (projects_by_id is None or job_pid in projects_by_id):
                resolved[name] = {"task_id": tid, "project_id": job_pid, "job": jkey}
            continue

        candidates = []
        for task in tasks_by_room.get(name, []):
            upd_ts = parse_epoch_seconds(task.get("updated_at"))
            if upd_ts is not None and upd_ts >= created_ts:
                candidates.append(task)
        if len(candidates) != 1:
            continue
        task = candidates[0]
        tid = str(task.get("id") or "").strip()
        pid = str(task.get("project_id") or "").strip()
        if pid and projects_by_id is not None and pid not in projects_by_id:
            continue
        resolved[name] = {"task_id": tid, "project_id": pid, "job": ""}

    return resolved


def rooms_by_task(
    live_rooms: list[dict[str, Any]],
    room_links: dict[str, dict[str, str]],
) -> dict[str, list[dict[str, Any]]]:
    """Invert room_links into task_id -> [live room dicts]."""
    by_name = {
        str(r["name"]): r
        for r in (live_rooms or [])
        if isinstance(r, dict) and r.get("name")
    }
    out: dict[str, list[dict[str, Any]]] = {}
    for rname, link in (room_links or {}).items():
        tid = str(link.get("task_id") or "").strip()
        row = by_name.get(rname)
        if tid and row is not None:
            out.setdefault(tid, []).append(row)
    return out
