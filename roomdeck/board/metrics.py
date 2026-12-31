"""Read-only TaskBoard metrics computed strictly from local public board state."""
from __future__ import annotations

import datetime as dt
from typing import Any

WINDOW_DAYS = 14

_STATE_ORDER = (
    "needs_you",
    "working",
    "waiting",
    "paused",
    "idle",
    "resting",
    "unknown",
    "done",
)


def _today_local() -> dt.date:
    return dt.datetime.now().astimezone().date()


def _parse_iso_day(raw: Any) -> dt.date | None:
    text = str(raw or "").strip()
    if len(text) < 10:
        return None
    head = text[:10]
    try:
        return dt.date.fromisoformat(head)
    except ValueError:
        return None


def compute_metrics(
    projects: list[dict[str, Any]],
    tasks: list[dict[str, Any]],
    *,
    today: dt.date | None = None,
) -> dict[str, Any]:
    ref_day = today or _today_local()
    days = [(ref_day - dt.timedelta(days=offset)).isoformat() for offset in range(WINDOW_DAYS - 1, -1, -1)]
    day_index = {d: {"day": d, "done": 0, "estimated": 0} for d in days}
    week_cutoff = ref_day - dt.timedelta(days=6)
    window_cutoff = ref_day - dt.timedelta(days=WINDOW_DAYS - 1)

    state_counts = {key: 0 for key in _STATE_ORDER}
    open_count = 0
    needs_count = 0
    working_count = 0
    overdue_count = 0
    done_7d = 0
    done_14d = 0

    proj_map: dict[str, dict[str, Any]] = {
        str(p["id"]): {
            "id": str(p["id"]),
            "name": str(p.get("name") or p["id"]),
            "open": 0,
            "working": 0,
            "needs_you": 0,
            "overdue": 0,
            "done_14d": 0,
        }
        for p in projects
        if isinstance(p, dict) and p.get("id")
    }
    unassigned_bucket = {
        "id": "",
        "name": "No project",
        "open": 0,
        "working": 0,
        "needs_you": 0,
        "overdue": 0,
        "done_14d": 0,
    }

    for task in tasks:
        if not isinstance(task, dict):
            continue
        status = str(task.get("status") or "open").lower()
        comp = str(task.get("computed_state") or ("done" if status == "done" else "idle")).lower()
        if comp not in state_counts:
            comp = "unknown"
        state_counts[comp] += 1

        pid = str(task.get("project_id") or "")
        bucket = proj_map.get(pid, unassigned_bucket)

        if status != "done":
            open_count += 1
            bucket["open"] += 1
            if comp == "needs_you":
                needs_count += 1
                bucket["needs_you"] += 1
            elif comp == "working":
                working_count += 1
                bucket["working"] += 1
            due = _parse_iso_day(task.get("due_date"))
            if due is not None and due < ref_day:
                overdue_count += 1
                bucket["overdue"] += 1
            continue

        done_day = _parse_iso_day(task.get("done_at") or task.get("updated_at"))
        if done_day is None:
            continue
        if done_day >= week_cutoff and done_day <= ref_day:
            done_7d += 1
        if done_day >= window_cutoff and done_day <= ref_day:
            done_14d += 1
            bucket["done_14d"] += 1
            slot = day_index.get(done_day.isoformat())
            if slot is not None:
                slot["done"] += 1
                if task.get("done_estimated"):
                    slot["estimated"] += 1

    project_rows = [row for row in proj_map.values()]
    if any(unassigned_bucket[k] for k in ("open", "working", "needs_you", "overdue", "done_14d")):
        project_rows.append(unassigned_bucket)
    project_rows.sort(key=lambda r: (-r["needs_you"], -r["working"], -r["overdue"], -r["open"], r["name"].lower()))

    return {
        "as_of": ref_day.isoformat(),
        "window_days": WINDOW_DAYS,
        "kpis": {
            "open": open_count,
            "needs_you": needs_count,
            "working": working_count,
            "overdue": overdue_count,
            "done_7d": done_7d,
            "done_14d": done_14d,
        },
        "throughput": [day_index[d] for d in days],
        "states": [{"state": key, "count": state_counts[key]} for key in _STATE_ORDER],
        "projects": project_rows,
        "unavailable": [
            {"id": "tokens", "label": "Token usage", "reason": "No local usage archive configured in standalone RoomDeck."},
            {"id": "quota", "label": "Quota snapshots", "reason": "External usage snapshots are not bundled."},
            {"id": "reviews", "label": "Review stats", "reason": "No external review log source configured."},
        ],
    }
