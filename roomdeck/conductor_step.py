"""Opt-in routine conductor automation script for standalone RoomDeck.

Handles repetitive conductor bookkeeping deterministically in Python so the conductor
AI room only wakes for genuine decisions:
- Flush due bundled notices (conductor_notices)
- Deliver queued PASS tickets once the conductor input is free
- Settle completed work-room RPT done reports (release traffic + close on close=request)
- Reap orphaned idle conductor-managed work rooms past the configured idle timeout
- Run idle parked-room handover & close (when enabled)

OFF by default. Enable in ~/.config/roomdeck/config.json:
  {"conductor": {"auto_step": true}}
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import fcntl
import json
import logging
import math
import os
import re
import time
from pathlib import Path
from typing import Any

from . import chat, conductor_notices, room, topics

log = logging.getLogger("roomdeck.conductor_step")

KILL_SWITCH_FILENAME = "conductor-step.disabled"
DEFAULT_ORPHAN_IDLE_S = 30 * 60
PASS_REDELIVERY_COOLDOWN_S = 5 * 60
_WORK_ROOM_RE = re.compile(r"^room-[1-9][0-9]?$")
_CLOSE_REQUEST_RE = re.compile(r"(?:^|\s)close=request(?:\s|$)")


def kill_switch_path() -> Path:
    return room.state_dir() / KILL_SWITCH_FILENAME


def cursor_path() -> Path:
    return topics.folder() / "conductor-cursor.json"


def audit_log_path() -> Path:
    return topics.folder() / "conductor-step.log"


def is_work_room(name: str) -> bool:
    return bool(_WORK_ROOM_RE.fullmatch(str(name or "")))


def _conductor_cfg() -> dict[str, Any]:
    cfg = room.config().get("conductor")
    return cfg if isinstance(cfg, dict) else {}


def is_enabled() -> bool:
    """True only when explicitly enabled in config or env and kill-switch file is absent."""
    if kill_switch_path().exists():
        return False
    env_val = os.environ.get("ROOMDECK_AUTO_STEP", "").strip().lower()
    if env_val in ("0", "false", "no", "off"):
        return False
    if env_val in ("1", "true", "yes", "on"):
        return True
    return _conductor_cfg().get("auto_step") is True


def orphan_idle_seconds() -> int:
    raw = _conductor_cfg().get("orphan_idle_seconds", DEFAULT_ORPHAN_IDLE_S)
    try:
        return max(60, int(raw))
    except (TypeError, ValueError):
        return DEFAULT_ORPHAN_IDLE_S


def _now_iso(ts: float | None = None) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts if ts is not None else time.time()))


def _parse_iso_epoch(raw: Any) -> float | None:
    if isinstance(raw, (int, float)):
        return float(raw)
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def _load_cursor() -> dict[str, Any]:
    data = topics.read_json(cursor_path(), {})
    if not isinstance(data, dict):
        data = {}
    data.setdefault("settled_reports", [])
    return data


def _save_cursor(cursor: dict[str, Any]) -> None:
    path = cursor_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    settled = cursor.get("settled_reports")
    if isinstance(settled, list) and len(settled) > 500:
        cursor["settled_reports"] = settled[-500:]
    topics.atomic(path, json.dumps(cursor, ensure_ascii=False, indent=2))


def _append_audit(record: dict[str, Any]) -> None:
    path = audit_log_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError as exc:
        log.warning("failed to write conductor-step audit log: %s", exc)


def room_input_is_free(target: str) -> bool:
    """True when target tmux room is ready for automatic input."""
    return room.is_ready_for_input(target)


def deliver_to_room(target: str, text: str, *, paste_wait_s: float = 0.25) -> bool:
    """Deliver a single line into a tmux room only when its input is free."""
    if not room_input_is_free(target):
        return False
    try:
        room.send_text(target, text)
        if paste_wait_s > 0:
            time.sleep(min(paste_wait_s, 1.0))
        return True
    except (OSError, room.RoomError) as exc:
        log.warning("deliver_to_room failed for %s: %s", target, exc)
        return False


def _list_rooms_with_idle(now: float) -> list[dict[str, Any]]:
    try:
        sessions = room.sessions()
    except (OSError, room.RoomError) as exc:
        log.warning("room.sessions failed: %s", exc)
        return []
    out = []
    for s in sessions:
        if not s.get("room"):
            continue
        name = s["name"]
        item = dict(s)
        idle_s = 0.0
        try:
            st = chat.room_status(name)
            item["open_turn"] = bool(st.get("open_turn"))
            item["pending_action"] = st.get("pending_action")
            mtime = st.get("log_mtime")
            if isinstance(mtime, (int, float)) and mtime > 0:
                idle_s = max(0.0, now - float(mtime))
        except Exception as exc:  # noqa: BLE001
            log.warning("room_status failed for %s: %s", name, exc)
            item.setdefault("open_turn", False)
            item.setdefault("pending_action", None)
        if idle_s == 0.0 and isinstance(item.get("created"), (int, float)) and item["created"] > 0:
            idle_s = max(0.0, now - float(item["created"]))
        item["idle_s"] = idle_s
        out.append(item)
    return out


def _safe_close_work_room(target: str, *, identity: str | None = None) -> None:
    if not is_work_room(target):
        raise ValueError(f"refusing to auto-close non-work room: {target}")
    room.mark_closed(target)
    room.close_room(target, identity=identity or None)


def _run_idle_handover_hook(rooms_list: list[dict[str, Any]], *, now: float, dry_run: bool) -> dict[str, Any]:
    try:
        from . import idle_handover
    except ImportError:
        return {"status": "unavailable"}
    return idle_handover.run_pass(rooms_list, now=now, dry_run=dry_run)


def _parse_created_epoch(raw: Any) -> float | None:
    """Parse tmux session_created (str or numeric epoch seconds) strictly inside the done-settle guard."""
    if isinstance(raw, bool) or raw is None:
        return None
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return None
    return val if math.isfinite(val) and val > 0 else None


def _is_conductor_managed_room(r_info: dict[str, Any]) -> bool:
    """True only for work rooms opened by conductor (@room_parent == conductor)."""
    return str(r_info.get("parent") or "").strip() == room.CONDUCTOR


def step(*, force: bool = False, dry_run: bool = False, now: float | None = None) -> dict[str, Any]:
    """Execute one serialized, idempotent conductor maintenance pass."""
    if not force and not is_enabled():
        return {"status": "disabled"}

    ts = time.time() if now is None else float(now)
    lock_path = topics.folder() / "conductor-step.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(lock_path, "w", encoding="utf-8") as lock_fh:
        try:
            fcntl.flock(lock_fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"status": "busy"}

        cursor = _load_cursor()
        settled_set = set(cursor.get("settled_reports") or [])
        rooms_list = _list_rooms_with_idle(ts)
        by_name = {r["name"]: r for r in rooms_list}

        result: dict[str, Any] = {
            "status": "ok",
            "ts": _now_iso(ts),
            "dry_run": dry_run,
            "notices": {"status": "skipped"},
            "passes_delivered": [],
            "done_settled": [],
            "orphans_closed": [],
            "idle_handover": {"status": "skipped"},
        }

        # 1. Flush due bundled notices to conductor when open and input is free.
        if room_input_is_free(room.CONDUCTOR):
            if dry_run:
                pending = conductor_notices.pending_notices()
                result["notices"] = {"status": "dry_run", "pending": len(pending)}
            else:
                result["notices"] = conductor_notices.flush_due(
                    lambda line: deliver_to_room(room.CONDUCTOR, line),
                    now=ts,
                )

        # 2. Drain open PASS tickets in receipt state (respecting recent `called` cooldown).
        result["passes_delivered"] = _drain_pending_passes(ts, dry_run=dry_run)

        # 2b. Flush persistent outbox entries (decisions, replies, handoffs).
        if not dry_run:
            result["outbox"] = topics.flush_outbox(deliver_fn=lambda target, line: deliver_to_room(target, line))

        # 3. Settle completed work-room RPT done reports with close=request.
        # Only settle when traffic[key] is currently unreleased, assigned to src, and the report is
        # at least as new as both the job's route timestamp and the live room's creation timestamp
        # (prevents closing a recycled or re-routed room on a stale report).
        traffic = topics.read_json(topics.folder() / "traffic", {})
        if not isinstance(traffic, dict):
            traffic = {}
        reports_dir = topics.folder() / "reports"
        if reports_dir.is_dir():
            for rpath in sorted(reports_dir.glob("*-RPT.json")):
                rep = topics.read_json(rpath)
                if not isinstance(rep, dict):
                    continue
                key = str(rep.get("key") or "")
                src = str(rep.get("room") or "")
                summary = str(rep.get("summary") or "").strip()
                if not key or key in settled_set or not is_work_room(src):
                    continue
                if not summary.startswith("done") or not _CLOSE_REQUEST_RE.search(summary):
                    continue
                job = traffic.get(key)
                if not isinstance(job, dict) or job.get("released") or job.get("room") != src:
                    continue
                rep_ts = _parse_iso_epoch(rep.get("ts"))
                job_at = _parse_iso_epoch(job.get("at"))
                if rep_ts is not None and job_at is not None and rep_ts < job_at:
                    continue
                r_info = by_name.get(src)
                if r_info:
                    if r_info.get("open_turn") or r_info.get("pending_action"):
                        continue
                    room_created = _parse_created_epoch(r_info.get("created"))
                    if rep_ts is not None and room_created is not None and rep_ts < room_created:
                        continue
                if not dry_run:
                    try:
                        topics.release(src, key)
                    except Exception as exc:  # noqa: BLE001
                        log.warning("topics.release failed for %s/%s: %s", src, key, exc)
                        continue
                    if r_info:
                        try:
                            _safe_close_work_room(src, identity=str(r_info.get("id") or "") or None)
                        except Exception as exc:  # noqa: BLE001
                            log.warning("close failed for %s: %s", src, exc)
                            continue
                        by_name.pop(src, None)
                    settled_set.add(key)
                    cursor["settled_reports"].append(key)
                result["done_settled"].append(key)

        # 4. Reap orphaned idle conductor-managed work rooms not bound to any active job.
        # Only rooms opened by conductor (@room_parent == "conductor") are eligible;
        # user-opened rooms are untouched even if they reuse a previously routed room name.
        traffic = topics.read_json(topics.folder() / "traffic", {})
        if not isinstance(traffic, dict):
            traffic = {}
        active_rooms = {
            str(v.get("room") or "")
            for v in traffic.values()
            if isinstance(v, dict) and not v.get("released") and v.get("room")
        }
        threshold = orphan_idle_seconds()
        for r_info in list(by_name.values()):
            name = r_info["name"]
            if not is_work_room(name) or name in active_rooms:
                continue
            if not _is_conductor_managed_room(r_info):
                continue
            if r_info.get("open_turn") or r_info.get("pending_action"):
                continue
            if r_info.get("state") == "working":
                continue
            if float(r_info.get("idle_s") or 0.0) < float(threshold):
                continue
            if not dry_run:
                try:
                    _safe_close_work_room(name, identity=str(r_info.get("id") or "") or None)
                    by_name.pop(name, None)
                except Exception as exc:  # noqa: BLE001
                    log.warning("orphan close failed for %s: %s", name, exc)
                    continue
            result["orphans_closed"].append(name)

        # 5. Idle parked-room handover & close (opt-in hook).
        result["idle_handover"] = _run_idle_handover_hook(list(by_name.values()), now=ts, dry_run=dry_run)

        # 5b. Project room wakes, rests, and timeout escalations.
        if not dry_run:
            try:
                from . import project_rooms
                if project_rooms.is_enabled():
                    result["project_rooms"] = project_rooms.tick(now=ts)
            except ImportError:
                pass

        # 6. Refresh status.md and persist cursor + audit record.
        if not dry_run:
            cursor["last_run_at"] = _now_iso(ts)
            _save_cursor(cursor)
            try:
                topics.refresh_card()
            except Exception as exc:  # noqa: BLE001
                log.warning("refresh_card failed: %s", exc)
            _append_audit(result)

        return result


def _drain_pending_passes(ts: float, *, dry_run: bool = False) -> list[str]:
    delivered: list[str] = []
    if not room_input_is_free(room.CONDUCTOR):
        return delivered
    for tpath in sorted(topics.folder().glob("t-*.json")):
        ticket = topics.read_json(tpath)
        if not isinstance(ticket, dict):
            continue
        if ticket.get("action") != "pass" or ticket.get("state") != "receipt":
            continue
        called_ts = ticket.get("called")
        if isinstance(called_ts, (int, float)) and (ts - float(called_ts)) < PASS_REDELIVERY_COOLDOWN_S:
            continue
        tid = str(ticket.get("id") or tpath.stem)
        msg_path = Path(str(ticket["msg"])) if ticket.get("msg") else (topics.folder() / f"{tid}.msg")
        if not msg_path.is_file():
            continue
        line = topics.format_pass_line(ticket, msg_path, sender="roomdeck")
        if dry_run:
            delivered.append(tid)
        elif deliver_to_room(room.CONDUCTOR, line):
            ticket["called"] = ts
            topics.atomic(tpath, json.dumps(ticket, ensure_ascii=False, indent=2))
            delivered.append(tid)
    return delivered


def maintenance_tick(*, now: float | None = None) -> dict[str, Any]:
    """Single lightweight tick called by the server background thread.

    Always retries queued delivery items (notices, PASS tickets, outbox) even when
    auto_step is off; room-closing automation stays strictly gated on its own config flags.
    """
    ts = time.time() if now is None else float(now)
    if is_enabled():
        return {"mode": "auto_step", "step": step(now=ts)}

    actions: dict[str, Any] = {"mode": "partial"}
    if conductor_notices.pending_notices():
        if room_input_is_free(room.CONDUCTOR):
            actions["notices"] = conductor_notices.flush_due(
                lambda line: deliver_to_room(room.CONDUCTOR, line),
                now=ts,
            )
        else:
            actions["notices"] = {"status": "conductor_busy"}
    passes = _drain_pending_passes(ts)
    if passes:
        actions["passes_delivered"] = passes
    if topics.read_outbox():
        actions["outbox"] = topics.flush_outbox(deliver_fn=lambda target, line: deliver_to_room(target, line))
    try:
        from . import project_rooms
        if project_rooms.is_enabled():
            actions["project_rooms"] = project_rooms.tick(now=ts)
    except ImportError:
        pass
    try:
        from . import idle_handover
        if idle_handover.is_enabled():
            actions["idle_handover"] = idle_handover.run_pass(_list_rooms_with_idle(ts), now=ts)
    except ImportError:
        pass
    if len(actions) == 1:
        return {"mode": "idle"}
    return actions


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="roomdeck-conductor-step")
    parser.add_argument("--once", action="store_true", help="run a single maintenance pass (default)")
    parser.add_argument("--force", action="store_true", help="run even when conductor.auto_step is false")
    parser.add_argument("--dry-run", action="store_true", help="report actions without mutating rooms or state")
    parser.add_argument("--status", action="store_true", help="print current opt-in config status and exit")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    args = parser.parse_args(argv)

    if args.status:
        idle_enabled = False
        try:
            from . import idle_handover
            idle_enabled = idle_handover.is_enabled()
        except ImportError:
            pass
        payload = {
            "enabled": is_enabled(),
            "notice_window_seconds": conductor_notices.window_seconds(),
            "orphan_idle_seconds": orphan_idle_seconds(),
            "idle_handover_close": idle_enabled,
            "pending_notices": len(conductor_notices.pending_notices()),
            "kill_switch": kill_switch_path().exists(),
        }
        if args.json:
            print(json.dumps(payload, ensure_ascii=False))
        else:
            print(
                f"auto_step={'on' if payload['enabled'] else 'off'} "
                f"notice_window={payload['notice_window_seconds']}s "
                f"orphan_idle={payload['orphan_idle_seconds']}s "
                f"idle_handover={'on' if payload['idle_handover_close'] else 'off'} "
                f"pending_notices={payload['pending_notices']}"
            )
        return 0

    res = step(force=args.force, dry_run=args.dry_run)
    if args.json:
        print(json.dumps(res, ensure_ascii=False))
    else:
        print(f"status={res['status']} passes={len(res.get('passes_delivered', []))} settled={len(res.get('done_settled', []))} orphans={len(res.get('orphans_closed', []))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
