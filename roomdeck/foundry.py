"""Pure payload builder and feature flag for the opt-in RoomDeck Foundry view.

Enable in ~/.config/roomdeck/config.json:
  {"foundry": {"enabled": true}}
"""
from __future__ import annotations

import hashlib
import time
from typing import Any

from . import foundry_flow, room
from .board import links as board_links

_EXCLUDED_ROOM_CARDS = frozenset({"main", "conductor", "watch"})
_QUESTION_TOOL_NAMES = frozenset({"AskUserQuestion", "request_user_input_async", "ask_question"})
_APPROVAL_ACTION_KINDS = frozenset({"permission_approval", "plan_approval"})
_TITLE_MAX = 80
_TEXT_MAX = 160
_SETUP_WAIT_SECONDS = 60.0


def _is_excluded_room_card(name: str) -> bool:
    return name in _EXCLUDED_ROOM_CARDS or room.is_project_room(name)


def settings() -> dict[str, Any]:
    cfg = room.config().get("foundry")
    return cfg if isinstance(cfg, dict) else {}


def is_enabled() -> bool:
    """OFF by default; only boolean true enables Foundry."""
    return settings().get("enabled") is True


def _action_hash(act: Any) -> str:
    if not isinstance(act, dict):
        return ""
    raw_id = str(act.get("id") or "").strip()
    if not raw_id:
        return ""
    return hashlib.sha256(raw_id.encode("utf-8")).hexdigest()[:12]


def _cut(value: Any, limit: int) -> str:
    text = " ".join(str(value or "").split()).strip()
    if len(text) <= limit:
        return text
    return text[: max(1, limit - 1)].rstrip() + "…"


def _room_ref(row: dict[str, Any]) -> str:
    existing = str(row.get("ref") or "").strip()
    if existing:
        return existing
    raw_id = str(row.get("id") or "").strip()
    if not raw_id:
        return ""
    return hashlib.sha256(raw_id.encode("utf-8")).hexdigest()[:12]


def is_remind_question_action(act: Any) -> bool:
    """Match deck.js isRemindQuestionAction()."""
    if not isinstance(act, dict) or act.get("kind") != "question":
        return False
    name = act.get("name")
    if name and name not in _QUESTION_TOOL_NAMES:
        return False
    qs = act.get("questions")
    if not isinstance(qs, list) or len(qs) != 1:
        return False
    q = qs[0]
    if not isinstance(q, dict) or q.get("multiSelect"):
        return False
    opts = q.get("options")
    return isinstance(opts, list) and 2 <= len(opts) <= 4


def is_remind_approval_room(row: dict[str, Any]) -> bool:
    """Match deck.js isRemindApprovalRoom()."""
    if not isinstance(row, dict):
        return False
    act = row.get("pendingAction")
    kind = act.get("kind") if isinstance(act, dict) else None
    return row.get("state") == "approval" or kind in _APPROVAL_ACTION_KINDS


def _is_open_ask(ask: Any) -> bool:
    if not isinstance(ask, dict):
        return False
    if ask.get("kind") in ("proposal", "completion", "notice"):
        return False
    if ask.get("next_action") == "none":
        return False
    return True


def _question_text(act: dict[str, Any]) -> str:
    qs = act.get("questions")
    if isinstance(qs, list) and qs and isinstance(qs[0], dict):
        text = qs[0].get("question") or qs[0].get("text") or qs[0].get("header") or ""
        if str(text).strip():
            return _cut(text, _TEXT_MAX)
    return "Question waiting for reply"


def _has_unreleased_jobs(jobs: Any) -> bool:
    if not isinstance(jobs, dict):
        return False
    for job in jobs.values():
        if not isinstance(job, dict):
            continue
        if not job.get("released") and job.get("state") != "hold":
            return True
    return False


def _project_id_for_room(rname: str, room_links: dict[str, dict[str, str]], projects_by_id: dict[str, dict[str, Any]]) -> str:
    if room.is_project_room(rname):
        cand = room.project_id_from_room(rname)
        return cand if cand in projects_by_id else ""
    return room_links.get(rname, {}).get("project_id", "")


def _paused_jobs_by_project(jobs: Any) -> dict[str, int]:
    counts: dict[str, int] = {}
    if not isinstance(jobs, dict):
        return counts
    for job in jobs.values():
        if not isinstance(job, dict) or job.get("state") != "hold":
            continue
        pid = str(job.get("project") or "").strip()
        if pid:
            counts[pid] = counts.get(pid, 0) + 1
    return counts


def build_payload(
    rows: list[dict[str, Any]],
    asks: list[dict[str, Any]],
    board: dict[str, Any],
    jobs: dict[str, Any] | None,
    now: float | None = None,
    project_rooms_data: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build the strictly allowlisted GET /api/foundry JSON payload."""
    now_ts = time.time() if now is None else now
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ts))
    board_status = str((board or {}).get("status") or "off")
    if board_status not in ("off", "ok", "error"):
        board_status = "error"

    raw_projects = list((board or {}).get("projects") or []) if board_status == "ok" else []
    open_tasks = list((board or {}).get("tasks") or []) if board_status == "ok" else []
    projects_by_id = {
        str(p["id"]): p for p in raw_projects if isinstance(p, dict) and p.get("id") and not p.get("archived")
    }
    tasks_by_id = {
        str(t["id"]): t for t in open_tasks if isinstance(t, dict) and t.get("id")
    }

    live_rows = [r for r in (rows or []) if isinstance(r, dict) and r.get("name")]
    by_name = {str(r["name"]): r for r in live_rows}
    room_links = board_links.resolve_room_links(live_rows, jobs, open_tasks, projects_by_id) if board_status == "ok" else {}

    you_row = by_name.get("main")
    you_running = bool(you_row and you_row.get("room"))
    you_obj = {
        "room": "main",
        "running": you_running,
        "state": str(you_row.get("state") or "unknown") if you_running else "stopped",
        "ref": _room_ref(you_row) if you_running else "",
    }

    cond_row = by_name.get("conductor")
    cond_running = bool(cond_row and cond_row.get("room"))
    cond_shown = cond_running or _has_unreleased_jobs(jobs)
    cond_obj = {
        "shown": cond_shown,
        "running": cond_running,
        "state": str(cond_row.get("state") or "unknown") if cond_running else "stopped",
        "ref": _room_ref(cond_row) if cond_running else "",
    }

    reminds: list[dict[str, Any]] = []
    remind_rooms: set[str] = set()

    for ask in asks or []:
        if not _is_open_ask(ask):
            continue
        rname = str(ask.get("room") or ask.get("from") or "main").strip()
        rrow = by_name.get(rname) if rname in by_name and by_name[rname].get("room") else None
        ref = _room_ref(rrow) if rrow else ""
        src_tid = str(ask.get("source_task_id") or ask.get("board_task") or "").strip()
        proj_id = ""
        if src_tid and src_tid in tasks_by_id:
            cand = str(tasks_by_id[src_tid].get("project_id") or "").strip()
            if cand in projects_by_id:
                proj_id = cand
        if not proj_id:
            proj_id = _project_id_for_room(rname, room_links, projects_by_id)
        text = _cut(ask.get("text") or ask.get("question") or "Pending question", _TEXT_MAX)
        reminds.append(
            {
                "kind": "question",
                "id": str(ask.get("id") or ""),
                "text": text,
                "room": rname,
                "ref": ref,
                "project": proj_id,
            }
        )
        if rname:
            remind_rooms.add(rname)

    # Waiting rooms across ALL live room rows except watch (so main and conductor count).
    for row in live_rows:
        if not row.get("room") or row["name"] == "watch":
            continue
        rname = str(row["name"])
        act = row.get("pendingAction")
        is_q = is_remind_question_action(act)
        is_a = is_remind_approval_room(row)
        if not is_q and not is_a:
            continue
        proj_id = _project_id_for_room(rname, room_links, projects_by_id)
        ref = _room_ref(row)
        if is_q:
            reminds.append(
                {
                    "kind": "question",
                    "id": "",
                    "action": _action_hash(act),
                    "text": _question_text(act),
                    "room": rname,
                    "ref": ref,
                    "project": proj_id,
                }
            )
        else:
            # Never expose command text or pendingAction details in Foundry.
            reminds.append(
                {
                    "kind": "approval",
                    "id": "",
                    "action": _action_hash(act),
                    "text": "Waiting for approval",
                    "room": rname,
                    "ref": ref,
                    "project": proj_id,
                }
            )
        remind_rooms.add(rname)

    for ask in asks or []:
        if not isinstance(ask, dict) or ask.get("kind") != "proposal":
            continue
        rname = str(ask.get("room") or ask.get("from") or "conductor").strip()
        rrow = by_name.get(rname) if rname in by_name and by_name[rname].get("room") else None
        ref = _room_ref(rrow) if rrow else ""
        src_tid = str(ask.get("source_task_id") or ask.get("board_task") or "").strip()
        proj_id = ""
        if src_tid and src_tid in tasks_by_id:
            cand = str(tasks_by_id[src_tid].get("project_id") or "").strip()
            if cand in projects_by_id:
                proj_id = cand
        if not proj_id:
            proj_id = _project_id_for_room(rname, room_links, projects_by_id)
        text = _cut(ask.get("recommend") or ask.get("text") or "Decision waiting", _TEXT_MAX)
        reminds.append(
            {
                "kind": "decision",
                "id": str(ask.get("id") or ""),
                "text": text,
                "room": rname,
                "ref": ref,
                "project": proj_id,
            }
        )

    open_counts: dict[str, int] = {}
    for task in open_tasks:
        pid = str(task.get("project_id") or "").strip()
        if pid in projects_by_id:
            open_counts[pid] = open_counts.get(pid, 0) + 1

    live_project_ids = {
        link.get("project_id", "")
        for rname, link in room_links.items()
        if not _is_excluded_room_card(rname) and by_name.get(rname, {}).get("room")
    }

    paused_counts = _paused_jobs_by_project(jobs)
    project_rooms_out: list[dict[str, Any]] = []
    project_room_ids: set[str] = set()
    for pj in project_rooms_data or []:
        if not isinstance(pj, dict):
            continue
        pid = str(pj.get("project") or "").strip()
        if not pid or pid not in projects_by_id:
            continue
        rname = room.project_room_name(pid) if room.PROJECT_ID_RE.fullmatch(pid) else ""
        rrow = by_name.get(rname) if rname and rname in by_name and by_name[rname].get("room") else None
        ref = _room_ref(rrow) if rrow else ""
        raw_state = str(pj.get("state") or "resting").strip().lower()
        if raw_state == "awake" and rrow:
            pj_state = str(rrow.get("state") or "awake")
        elif raw_state == "starting" and rrow:
            created = board_links.parse_epoch_seconds(rrow.get("created"))
            if created is not None and (now_ts - created) >= _SETUP_WAIT_SECONDS:
                pj_state = "setup"
            else:
                pj_state = "starting"
        elif raw_state in ("starting", "setup", "resting", "awake"):
            pj_state = raw_state
        else:
            pj_state = "resting"
        project_room_ids.add(pid)
        project_rooms_out.append(
            {
                "project": pid,
                "name": _cut(pj.get("name") or projects_by_id[pid].get("name") or pid, _TITLE_MAX),
                "ref": ref,
                "state": pj_state,
                "client": str(pj.get("client") or ""),
                "queued": int(pj.get("queued") or 0),
                "questions": int(pj.get("questions") or 0),
                "pausedJobs": paused_counts.get(pid, 0),
            }
        )

    projects_out: list[dict[str, Any]] = []
    for pid, proj in projects_by_id.items():
        cnt = open_counts.get(pid, 0)
        if cnt > 0 or pid in live_project_ids or pid in project_room_ids:
            projects_out.append(
                {
                    "id": pid,
                    "name": _cut(proj.get("name") or pid, _TITLE_MAX),
                    "openTasks": cnt,
                }
            )

    def _room_sort_key(item: dict[str, Any]) -> tuple[int, str]:
        needs_you = item["state"] == "approval" or item["name"] in remind_rooms
        if needs_you:
            rank = 0
        elif item["state"] == "working":
            rank = 1
        elif item["state"] in ("input", "idle", "standby"):
            rank = 2
        elif item["state"] == "failed":
            rank = 3
        elif item["state"] == "ended":
            rank = 4
        else:
            rank = 5
        return (rank, item["name"])

    rooms_out: list[dict[str, Any]] = []
    for row in live_rows:
        if not row.get("room") or _is_excluded_room_card(str(row["name"])):
            continue
        rname = str(row["name"])
        link = room_links.get(rname, {})
        rooms_out.append(
            {
                "name": rname,
                "ref": _room_ref(row),
                "title": _cut(row.get("label") or rname, _TITLE_MAX),
                "state": str(row.get("state") or "unknown"),
                "client": str(row.get("client") or ""),
                "model": str(row.get("model") or ""),
                "effort": str(row.get("effort") or ""),
                "project": link.get("project_id", ""),
                "task": link.get("task_id", ""),
            }
        )
    rooms_out.sort(key=_room_sort_key)

    flow = foundry_flow.build_flow(live_rows, asks, board, jobs, room_links)

    return {
        "at": stamp,
        "taskboard": board_status,
        "you": you_obj,
        "conductor": cond_obj,
        "projects": projects_out,
        "projectRooms": project_rooms_out,
        "rooms": rooms_out,
        "reminds": reminds,
        "flow": flow,
    }
