"""Pure flow classifier shared by Foundry Live and Kanban views.

Uses TaskBoard's compute_state and resolve_room_links as the single state rule.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from . import room
from .board import links as board_links
from .board import state as board_state

VALID_LANES = ("plan", "build", "review")
KANBAN_COLS = ("open", "doing", "waiting", "needs_you", "done")
LIVE_LANES = ("waiting", "plan", "build", "review", "done")
NODE_CAP = 200
_EXCLUDED_ROOMS = frozenset({"main", "conductor", "watch"})


def _is_excluded_room(name: str) -> bool:
    return name in _EXCLUDED_ROOMS or room.is_project_room(name)


def is_review_job(job_key: str, job: dict[str, Any] | None) -> bool:
    key = str(job_key or "").strip()
    if key.startswith("rev-") or key.startswith("consult-"):
        return True
    if isinstance(job, dict) and str(job.get("lane") or "").strip().lower() == "review":
        return True
    return False


def _job_lane(job: dict[str, Any] | None) -> str:
    if not isinstance(job, dict):
        return ""
    raw = str(job.get("lane") or "").strip().lower()
    return raw if raw in VALID_LANES else ""


def _cut(value: Any, limit: int = 80) -> str:
    text = " ".join(str(value or "").split()).strip()
    if len(text) <= limit:
        return text
    return text[: max(1, limit - 1)].rstrip() + "…"


def classify_node(
    computed_state: str,
    *,
    has_live_room: bool,
    only_review_rooms: bool,
    has_review_room: bool,
    job_lane: str = "",
) -> tuple[str, str, str]:
    """Return (kanban_col, live_lane, mark) using the 10-rule priority table."""
    st = str(computed_state or "").strip().lower()
    lane = job_lane if job_lane in VALID_LANES else ""
    if st == "done":
        return "done", "done", ""
    if st == "needs_you":
        return "needs_you", "review", "Needs you"
    if has_live_room and only_review_rooms:
        return "doing", "review", "Review"
    if st == "working":
        return "doing", lane or "build", ("Review" if has_review_room else "")
    if st == "waiting":
        return "waiting", "waiting", ""
    if st == "paused":
        return "waiting", "waiting", "Paused"
    if st == "unknown":
        if has_live_room:
            return "doing", lane or "build", "Unknown"
        return "open", "waiting", "Unknown"
    if st == "idle" and has_live_room:
        return "doing", lane or "build", ("Review" if has_review_room else "Ready")
    if st == "resting":
        return "open", "waiting", "Resting"
    return "open", lane or "waiting", "Queued"


def _is_overdue(due_date: str, computed_state: str, today_str: str) -> bool:
    due = str(due_date or "").strip()
    if not due or computed_state == "done":
        return False
    return due < today_str


def _room_state_to_task_state(room_state: str) -> str:
    st = str(room_state or "").strip().lower()
    if st == "approval":
        return "needs_you"
    if st == "working":
        return "working"
    if st in ("input", "idle", "ended"):
        return "idle"
    return "unknown"


def build_flow(
    live_rows: list[dict[str, Any]],
    asks: list[dict[str, Any]],
    board: dict[str, Any],
    jobs: dict[str, Any] | None,
    room_links: dict[str, dict[str, str]],
    *,
    today_iso: str | None = None,
) -> dict[str, Any]:
    """Build the allowlisted `flow` object for GET /api/foundry."""
    today_str = today_iso or date.today().isoformat()
    board_status = str((board or {}).get("status") or "off")
    open_tasks = list((board or {}).get("tasks") or []) if board_status == "ok" else []
    done_rows = list((board or {}).get("done") or []) if board_status == "ok" else []
    done_counts = dict((board or {}).get("done_counts") or {}) if board_status == "ok" else {}
    projects_by_id = {
        str(p["id"]): p for p in ((board or {}).get("projects") or [])
        if isinstance(p, dict) and p.get("id") and not p.get("archived")
    } if board_status == "ok" else {}

    jobs_dict = jobs if isinstance(jobs, dict) else {}
    by_name = {str(r["name"]): r for r in live_rows if isinstance(r, dict) and r.get("name")}
    linked_rooms = board_links.rooms_by_task(live_rows, room_links)

    # Map asks to tasks via shared task_of helper so proposals/job keys match.
    asks_by_task: dict[str, list[dict[str, Any]]] = {}
    for ask in asks or []:
        if not isinstance(ask, dict):
            continue
        if ask.get("kind") in ("notice", "completion") or ask.get("next_action") == "none":
            continue
        raw_key = str(ask.get("source_task_id") or ask.get("board_task") or "").strip()
        if not raw_key:
            continue
        tid = board_links.task_of(raw_key, jobs_dict, open_tasks)
        if tid:
            asks_by_task.setdefault(tid, []).append(ask)

    nodes_all: list[dict[str, Any]] = []
    cols_by_proj: dict[str, dict[str, int]] = {}

    def _bump_col(pid: str, col: str) -> None:
        bucket = cols_by_proj.setdefault(pid, {c: 0 for c in KANBAN_COLS})
        if col in bucket:
            bucket[col] += 1

    for pid, cnt in done_counts.items():
        if pid and pid not in projects_by_id:
            continue
        bucket = cols_by_proj.setdefault(str(pid or ""), {c: 0 for c in KANBAN_COLS})
        bucket["done"] = int(cnt or 0)

    for task in open_tasks:
        if not isinstance(task, dict) or not task.get("id"):
            continue
        tid = str(task["id"])
        pid = str(task.get("project_id") or "").strip()
        if pid and pid not in projects_by_id:
            pid = ""
        t_rooms = [r for r in linked_rooms.get(tid, []) if not _is_excluded_room(str(r.get("name") or ""))]
        t_jobs = board_links.jobs_of_task(tid, jobs_dict, include_held=True)
        all_held = bool(t_jobs) and all(j.get("state") == "hold" for _k, j in t_jobs)
        job_info = {"state": "hold"} if all_held else None

        st_res = board_state.compute_state(
            task,
            linked_rooms=t_rooms,
            open_asks=asks_by_task.get(tid, []),
            job_info=job_info,
        )
        comp_state = st_res["state"]

        # Review vs build lane determined from live room links, else active jobs.
        review_flags: list[bool] = []
        primary_lane = ""
        for r in t_rooms:
            rname = str(r.get("name") or "")
            jkey = str(room_links.get(rname, {}).get("job") or "")
            jobj = jobs_dict.get(jkey) if jkey else None
            review_flags.append(is_review_job(jkey, jobj))
            jl = _job_lane(jobj)
            if jl and not primary_lane and not is_review_job(jkey, jobj):
                primary_lane = jl
        if not primary_lane:
            for jkey, jobj in t_jobs:
                if jobj.get("state") == "hold":
                    continue
                jl = _job_lane(jobj)
                if jl:
                    primary_lane = jl
                    break
        has_live = bool(t_rooms)
        only_review = bool(review_flags) and all(review_flags)
        has_review = any(review_flags)

        col, lane, mark = classify_node(
            comp_state,
            has_live_room=has_live,
            only_review_rooms=only_review,
            has_review_room=has_review,
            job_lane=primary_lane,
        )
        _bump_col(pid, col)
        due = str(task.get("due_date") or "").strip()
        nodes_all.append(
            {
                "id": tid,
                "title": _cut(task.get("title") or tid, 80),
                "project": pid,
                "col": col,
                "lane": lane,
                "mark": mark,
                "rooms": [str(r.get("name") or "") for r in t_rooms if r.get("name")],
                "due": due,
                "late": _is_overdue(due, comp_state, today_str),
                "after": board_links.after_tasks(tid, jobs_dict, open_tasks),
            }
        )

    # Unlinked live worker rooms get their own card by room state.
    linked_room_names = set(room_links.keys())
    for r in live_rows:
        rname = str(r.get("name") or "").strip()
        if not rname or not r.get("room") or _is_excluded_room(rname):
            continue
        if rname in linked_room_names:
            continue
        jkey = ""
        jobj = None
        for k, j in jobs_dict.items():
            if not isinstance(j, dict) or j.get("released") or j.get("state") == "hold":
                continue
            if str(j.get("room") or "").strip() == rname:
                jkey, jobj = str(k), j
                break
        comp_state = _room_state_to_task_state(str(r.get("state") or "unknown"))
        is_rev = is_review_job(jkey, jobj)
        col, lane, mark = classify_node(
            comp_state,
            has_live_room=True,
            only_review_rooms=is_rev,
            has_review_room=is_rev,
            job_lane=_job_lane(jobj),
        )
        _bump_col("", col)
        nodes_all.append(
            {
                "id": f"room:{rname}",
                "title": _cut(r.get("label") or rname, 80),
                "project": "",
                "col": col,
                "lane": lane,
                "mark": mark,
                "rooms": [rname],
                "due": "",
                "late": False,
                "after": [],
            }
        )

    more = len(nodes_all) > NODE_CAP
    nodes = nodes_all[:NODE_CAP]

    done_out = [
        {
            "id": str(d.get("id") or ""),
            "project": str(d.get("project_id") or ""),
            "title": _cut(d.get("title") or d.get("id") or "", 80),
            "done_at": str(d.get("done_at") or ""),
            "estimated": bool(d.get("estimated")),
        }
        for d in done_rows
        if isinstance(d, dict) and d.get("id")
    ]

    return {
        "nodes": nodes,
        "done": done_out,
        "cols": cols_by_proj,
        "more": more,
    }
