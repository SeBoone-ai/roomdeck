"""Single source of truth for computing a TaskBoard row's display state."""
from __future__ import annotations

from typing import Any

STATE_PRIORITY = (
    "needs_you",
    "working",
    "waiting",
    "paused",
    "unknown",
    "idle",
    "resting",
    "done",
)

STATE_LABELS = {
    "needs_you": "Needs you",
    "working": "Working",
    "waiting": "Waiting",
    "paused": "Paused",
    "unknown": "Unknown",
    "idle": "Idle",
    "resting": "Resting",
    "done": "Done",
}

VALID_MANUAL_STATUSES = ("open", "waiting", "paused", "resting", "done")


def has_remaining_items(task: dict[str, Any]) -> bool:
    rem = task.get("remaining")
    if isinstance(rem, list):
        return any(str(item).strip() for item in rem)
    if isinstance(rem, str):
        return bool(rem.strip())
    return False


def compute_state(
    task: dict[str, Any],
    *,
    linked_rooms: list[dict[str, Any]] | None = None,
    open_asks: list[dict[str, Any]] | None = None,
    job_info: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute the effective state of a task row from task fields, live rooms, and asks.

    Priority: needs_you > working > waiting > paused > unknown > idle > resting,
    with done in its own terminal slot. Answered asks are ignored. A task with
    non-empty remaining items is never reported as done.
    """
    manual = str(task.get("status") or "open").strip().lower()
    remaining = has_remaining_items(task)
    rooms = list(linked_rooms or [])
    asks = [
        a for a in (open_asks or [])
        if isinstance(a, dict) and not a.get("answered") and a.get("kind") != "notice"
    ]
    reasons: list[str] = []

    if manual == "done" and not remaining:
        return {"state": "done", "label": STATE_LABELS["done"], "reasons": ["marked done"]}

    # 1. needs_you: unanswered ask or room awaiting approval/reply
    if asks:
        reasons.append(f"{len(asks)} unanswered ask(s)")
    for r in rooms:
        r_state = str(r.get("state") or "").lower()
        if r.get("pendingAction") or r_state == "approval":
            reasons.append(f"room {r.get('name', '?')} needs reply")
    if reasons:
        return {"state": "needs_you", "label": STATE_LABELS["needs_you"], "reasons": reasons}

    # 2. working: any linked room actively working
    working_rooms = [
        r.get("name", "?") for r in rooms
        if isinstance(r, dict) and (r.get("open_turn") or str(r.get("state") or "").lower() == "working")
    ]
    if working_rooms:
        return {
            "state": "working",
            "label": STATE_LABELS["working"],
            "reasons": [f"room {name} working" for name in working_rooms],
        }

    # 3. waiting: explicit waiting_on or manual waiting status
    waiting_on = str(task.get("waiting_on") or "").strip()
    if waiting_on:
        return {"state": "waiting", "label": STATE_LABELS["waiting"], "reasons": [f"waiting on {waiting_on}"]}
    if manual == "waiting":
        return {"state": "waiting", "label": STATE_LABELS["waiting"], "reasons": ["waiting"]}

    # 4. paused: held job or manual paused status
    if isinstance(job_info, dict) and job_info.get("state") == "hold":
        return {"state": "paused", "label": STATE_LABELS["paused"], "reasons": ["job paused with handover"]}
    if manual == "paused":
        return {"state": "paused", "label": STATE_LABELS["paused"], "reasons": ["paused"]}

    # 5. unknown: linked room unreadable / failed / unknown state
    for r in rooms:
        if not isinstance(r, dict):
            return {"state": "unknown", "label": STATE_LABELS["unknown"], "reasons": ["room state unreadable"]}
        r_state = str(r.get("state") or "").lower()
        if r_state in ("unknown", "failed", "unreadable", ""):
            return {
                "state": "unknown",
                "label": STATE_LABELS["unknown"],
                "reasons": [f"room {r.get('name', '?')} state is {r_state or 'unknown'}"],
            }

    # 6. idle: linked room ready for input, or done blocked by remaining items
    if manual == "done" and remaining:
        return {"state": "idle", "label": STATE_LABELS["idle"], "reasons": ["remaining items block done"]}
    for r in rooms:
        if str(r.get("state") or "").lower() in ("input", "idle", "ended"):
            return {"state": "idle", "label": STATE_LABELS["idle"], "reasons": [f"room {r.get('name', '?')} ready"]}

    # 7. resting: explicitly parked/resting
    if manual == "resting":
        return {"state": "resting", "label": STATE_LABELS["resting"], "reasons": ["resting"]}

    return {"state": "idle", "label": STATE_LABELS["idle"], "reasons": []}


def sort_key(row: dict[str, Any]) -> tuple[int, int, str]:
    st = str(row.get("computed_state") or row.get("state") or "idle")
    try:
        rank = STATE_PRIORITY.index(st)
    except ValueError:
        rank = STATE_PRIORITY.index("unknown")
    prio = int(row.get("priority") or 2)
    return (rank, prio, str(row.get("updated_at") or ""))
