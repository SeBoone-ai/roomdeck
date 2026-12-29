"""Opt-in idle handover and auto-close for parked work rooms.

When enabled in ~/.config/roomdeck/config.json:
  {"conductor": {"idle_handover_close": {"enabled": true, "idle_minutes": 30}}}

A work room (room-N) that has parked its job (RPT <task_id> park ... close=keep) and
remains quiet past idle_minutes is asked to write a short resume handover file. Once
that file exists (or after answer_minutes with an automatic fallback note), the tmux
room is closed cleanly first, then the job is marked state="hold" with its handover_path
(visible in status.md and `roomdeck-topics overview`, and resumable in a fresh room via
`roomdeck-topics route`), and `conductor` is notified.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Any

from . import chat, conductor_notices, conductor_step, room, topics

log = logging.getLogger("roomdeck.idle_handover")

DEFAULT_IDLE_MINUTES = 30
DEFAULT_ANSWER_MINUTES = 15
KILL_SWITCH_FILENAME = "idle-handover-close.disabled"
_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9_.-]+")
_TIMER_RUNNING_RE = re.compile(r"\b(?:timer|cron)\s+running\b", re.IGNORECASE)


def _tail_jsonl(path: Path, max_bytes: int = 512_000) -> list[dict[str, Any]]:
    try:
        size = path.stat().st_size
        with path.open("rb") as fh:
            if size > max_bytes:
                fh.seek(size - max_bytes)
                fh.readline()  # discard partial first line
            raw = fh.read().decode("utf-8", errors="ignore")
    except OSError:
        return []
    out: list[dict[str, Any]] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, dict):
            out.append(obj)
    return out


def detect_active_timers_in_transcript(cli: str, log_path: Path, *, now: float | None = None) -> list[str]:
    """Detect active in-CLI cron/timer jobs directly from a room's transcript JSONL."""
    if not log_path or not log_path.is_file():
        return []
    ts = time.time() if now is None else float(now)
    cli_name = str(cli or "").lower()
    records = _tail_jsonl(log_path)
    if not records:
        return []

    active: dict[str, str] = {}
    if cli_name == "claude":
        pending_creates: dict[str, str] = {}
        for rec in records:
            msg = rec.get("message") if isinstance(rec.get("message"), dict) else {}
            content = msg.get("content")
            if not isinstance(content, list):
                continue
            for block in content:
                if not isinstance(block, dict):
                    continue
                btype = block.get("type")
                if btype == "tool_use":
                    name = str(block.get("name") or "")
                    tid = str(block.get("id") or "")
                    inp = block.get("input") if isinstance(block.get("input"), dict) else {}
                    if name == "CronCreate" and tid:
                        pending_creates[tid] = str(inp.get("cron") or "cron")
                    elif name == "CronDelete":
                        target_id = str(inp.get("id") or "")
                        if target_id:
                            active.pop(target_id, None)
                elif btype == "tool_result":
                    tuid = str(block.get("tool_use_id") or "")
                    if tuid in pending_creates and not block.get("is_error"):
                        raw_res = block.get("content")
                        txt = raw_res if isinstance(raw_res, str) else json.dumps(raw_res)
                        m = re.search(r"\b(cron_[A-Za-z0-9_-]+|[A-Za-z0-9]*[0-9_][A-Za-z0-9_-]{3,})\b", txt)
                        job_id = m.group(1) if m else tuid
                        active[job_id] = pending_creates.pop(tuid)
        # Include any pending CronCreate that hasn't emitted a result yet
        active.update(pending_creates)
        return sorted(active.keys())

    if cli_name == "agy":
        pending_sched: dict[str, float | None] = {}
        for rec in records:
            # Handle both transcript tool_call shapes
            tname = str(rec.get("name") or rec.get("tool_name") or "")
            args = rec.get("args") if isinstance(rec.get("args"), dict) else rec.get("input")
            if not isinstance(args, dict):
                args = {}
            if tname == "schedule":
                cid = str(rec.get("id") or rec.get("call_id") or f"sched-{len(active) + len(pending_sched)}")
                dur = args.get("DurationSeconds")
                rec_ts = rec.get("timestamp")
                expires: float | None = None
                if isinstance(dur, (int, float)) and isinstance(rec_ts, (int, float)):
                    expires = float(rec_ts) + float(dur)
                if expires is None or expires > ts:
                    active[cid] = str(args.get("CronExpression") or f"{dur}s")
            elif tname == "manage_task" and str(args.get("Action") or "") == "kill":
                kid = str(args.get("TaskId") or "")
                if kid:
                    for key in list(active.keys()):
                        if key == kid or kid.endswith(key):
                            active.pop(key, None)
            elif rec.get("type") == "tool_result" or "result" in rec:
                txt = json.dumps(rec)
                if _TIMER_RUNNING_RE.search(txt):
                    cid = str(rec.get("id") or rec.get("tool_use_id") or "timer")
                    active.setdefault(cid, "timer")
        return sorted(active.keys())

    return []


def room_has_active_timer(room_name: str, r_info: dict[str, Any], *, now: float | None = None) -> bool:
    """True when a room has an active background timer via metadata OR live transcript."""
    if has_active_timer(r_info):
        return True
    if not room_name:
        return False
    try:
        info = chat.bind_info(room_name)
    except Exception:  # noqa: BLE001
        return False
    if not isinstance(info, dict):
        return False
    cli = str(info.get("cli") or "")
    lpath = info.get("path")
    if not lpath:
        return False
    path = Path(lpath)
    return bool(detect_active_timers_in_transcript(cli, path, now=now))


def has_active_timer(r_info: dict[str, Any]) -> bool:
    """True when a room reports an active background timer/cron that closing would kill."""
    if not isinstance(r_info, dict):
        return False
    if r_info.get("has_active_timer") is True:
        return True
    timers = r_info.get("active_timers")
    if isinstance(timers, (list, tuple, set, dict)) and len(timers) > 0:
        return True
    if isinstance(timers, int) and not isinstance(timers, bool) and timers > 0:
        return True
    summary = str(r_info.get("summary") or "")
    if summary and _TIMER_RUNNING_RE.search(summary):
        return True
    return False


def kill_switch_path() -> Path:
    return room.state_dir() / KILL_SWITCH_FILENAME


def state_path() -> Path:
    return topics.folder() / "idle-handover-state.json"


def _raw_setting() -> Any:
    cfg = room.config().get("conductor")
    if not isinstance(cfg, dict):
        return False
    return cfg.get("idle_handover_close", False)


def is_enabled() -> bool:
    """OFF by default until enabled in config.json or ROOMDECK_IDLE_HANDOVER_CLOSE=1."""
    if kill_switch_path().exists():
        return False
    env_val = os.environ.get("ROOMDECK_IDLE_HANDOVER_CLOSE", "").strip().lower()
    if env_val in ("0", "false", "no", "off"):
        return False
    if env_val in ("1", "true", "yes", "on"):
        return True
    raw = _raw_setting()
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, dict):
        return raw.get("enabled") is True
    return False


def idle_seconds() -> int:
    raw = _raw_setting()
    minutes = raw.get("idle_minutes", DEFAULT_IDLE_MINUTES) if isinstance(raw, dict) else DEFAULT_IDLE_MINUTES
    try:
        return max(60, int(minutes) * 60)
    except (TypeError, ValueError):
        return DEFAULT_IDLE_MINUTES * 60


def answer_seconds() -> int:
    raw = _raw_setting()
    minutes = raw.get("answer_minutes", DEFAULT_ANSWER_MINUTES) if isinstance(raw, dict) else DEFAULT_ANSWER_MINUTES
    try:
        return max(60, int(minutes) * 60)
    except (TypeError, ValueError):
        return DEFAULT_ANSWER_MINUTES * 60


def _safe_id(task_id: str) -> str:
    cleaned = _SAFE_NAME_RE.sub("_", str(task_id or "").strip()).strip("._")
    return cleaned[:100] or "job"


def handover_path(task_id: str) -> Path:
    return topics.folder() / "handovers" / f"{_safe_id(task_id)}.md"


def resume_brief(task_id: str) -> str:
    hpath = handover_path(task_id)
    return f"RESUME {task_id}: read handover at {hpath} and continue from where the previous room paused."


def _load_state() -> dict[str, Any]:
    data = topics.read_json(state_path(), {})
    return data if isinstance(data, dict) else {}


def _save_state(data: dict[str, Any]) -> None:
    p = state_path()
    p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    topics.atomic(p, json.dumps(data, ensure_ascii=False, indent=2))


def _latest_park_report(task_id: str) -> dict[str, Any] | None:
    rpath = topics.folder() / "reports" / f"{task_id}-RPT.json"
    rep = topics.read_json(rpath)
    if not isinstance(rep, dict):
        return None
    summary = str(rep.get("summary") or "").strip()
    if not summary.startswith("park"):
        return None
    return rep


def _write_fallback_handover(task_id: str, room_name: str, report: dict[str, Any], ts: float) -> Path:
    hpath = handover_path(task_id)
    hpath.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))
    content = (
        f"# Automatic Handover ({task_id})\n\n"
        f"- task_id: {task_id}\n"
        f"- previous_room: {room_name}\n"
        f"- generated_at: {stamp}\n"
        f"- reason: room remained quiet past handover answer timeout\n"
        f"- last_report: {report.get('summary') or ''}\n"
    )
    topics.atomic(hpath, content)
    return hpath


def run_pass(rooms_list: list[dict[str, Any]], *, now: float | None = None, dry_run: bool = False) -> dict[str, Any]:
    """Request handovers for quiet parked work rooms and close them once handed over."""
    if not is_enabled():
        return {"status": "disabled"}

    ts = time.time() if now is None else float(now)
    idle_limit = idle_seconds()
    answer_limit = answer_seconds()
    by_name = {r["name"]: r for r in rooms_list if isinstance(r, dict) and r.get("name")}
    traffic = topics.read_json(topics.folder() / "traffic", {})
    if not isinstance(traffic, dict):
        traffic = {}
    pending = _load_state()
    changed = False

    result: dict[str, Any] = {
        "status": "ok",
        "requested": [],
        "closed": [],
        "fallback_written": [],
        "skipped_timers": [],
    }

    for task_id, job in sorted(traffic.items()):
        if not isinstance(job, dict) or job.get("released"):
            continue
        room_name = str(job.get("room") or "")
        if not conductor_step.is_work_room(room_name):
            continue
        r_info = by_name.get(room_name)
        if not r_info:
            continue
        if r_info.get("open_turn") or r_info.get("pending_action") or r_info.get("state") == "working":
            continue
        if room_has_active_timer(room_name, r_info, now=ts):
            result["skipped_timers"].append(room_name)
            continue
        park_rep = _latest_park_report(task_id)
        if park_rep is None:
            continue

        hpath = handover_path(task_id)
        rec = pending.get(task_id)
        room_id = str(r_info.get("id") or "")
        idle_s = float(r_info.get("idle_s") or 0.0)

        # Phase 1: not yet requested (or room identity changed); request handover once quiet >= idle_limit.
        if not isinstance(rec, dict) or rec.get("room_id") != room_id:
            if idle_s < float(idle_limit):
                continue
            prompt = (
                f"HANDOVER {task_id}: write a short resume note to {hpath} "
                f"so this room can sleep cleanly."
            )
            if dry_run:
                result["requested"].append(task_id)
                continue
            if conductor_step.deliver_to_room(room_name, prompt):
                pending[task_id] = {
                    "room": room_name,
                    "room_id": room_id,
                    "requested_at": ts,
                    "handover_path": str(hpath),
                }
                changed = True
                result["requested"].append(task_id)
            continue

        # Phase 2: already requested; close once handover file exists or answer_limit elapsed (while quiet).
        has_file = hpath.is_file() and hpath.stat().st_size > 0
        req_at = float(rec.get("requested_at") or ts)
        timed_out = (ts - req_at) >= float(answer_limit) and idle_s >= float(answer_limit)
        if not has_file and not timed_out:
            continue

        if dry_run:
            result["closed"].append(room_name)
            continue

        if not has_file and timed_out:
            _write_fallback_handover(task_id, room_name, park_rep, ts)
            result["fallback_written"].append(task_id)

        # Close the tmux room FIRST; only mark the job held if the close succeeds.
        try:
            conductor_step._safe_close_work_room(room_name, identity=room_id or None)
        except Exception as exc:  # noqa: BLE001
            log.warning("idle_handover close failed for %s: %s", room_name, exc)
            continue

        topics.hold_job(task_id, hpath, ts=ts)
        conductor_notices.enqueue_or_deliver(
            room_name,
            "INFO",
            task_id,
            f"slept after idle handover; handover={hpath}",
            deliver_fn=lambda line: conductor_step.deliver_to_room(room.CONDUCTOR, line),
            now=ts,
        )
        pending.pop(task_id, None)
        changed = True
        result["closed"].append(room_name)

    if changed and not dry_run:
        _save_state(pending)
    return result
