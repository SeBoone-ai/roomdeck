"""Project room lifecycle, state storage, wake/rest coordination, and CLI.

OFF by default. Enable in ~/.config/roomdeck/config.json:
  {"taskboard": {"enabled": true}, "project_rooms": {"enabled": true}}
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import json
import logging
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
import time
from typing import Any

from . import ask_store, board, chat, idle_handover, room, topics

log = logging.getLogger("roomdeck.project_rooms")

KILL_SWITCH_FILENAME = "project-rooms.disabled"
DEFAULT_IDLE_MINUTES = 30
DEFAULT_MAX_AWAKE = 3
DEFAULT_REST_TIMEOUT_MINUTES = 15
DEFAULT_ESCALATION_TIMEOUT_MINUTES = 15
HANDOFF_TEMPLATE = """# {name}
## Goal
## Current state
## Decisions
## Open questions
## Running and paused workers
## Next step
"""
AUTO_REST_MARKER = "<!-- roomdeck:auto-rest -->"


def _cfg() -> dict[str, Any]:
    raw = room.config().get("project_rooms")
    return raw if isinstance(raw, dict) else {}


def kill_switch_path() -> Path:
    return room.state_dir() / KILL_SWITCH_FILENAME


def is_enabled() -> bool:
    """True only when project_rooms and taskboard are both enabled and kill switch is absent."""
    if kill_switch_path().exists():
        return False
    if not board.is_enabled():
        return False
    return _cfg().get("enabled") is True


def idle_minutes() -> int:
    try:
        return max(1, int(_cfg().get("idle_minutes", DEFAULT_IDLE_MINUTES)))
    except (TypeError, ValueError):
        return DEFAULT_IDLE_MINUTES


def max_awake() -> int:
    try:
        return max(1, int(_cfg().get("max_awake", DEFAULT_MAX_AWAKE)))
    except (TypeError, ValueError):
        return DEFAULT_MAX_AWAKE


def rest_timeout_minutes() -> int:
    try:
        return max(1, int(_cfg().get("rest_timeout_minutes", DEFAULT_REST_TIMEOUT_MINUTES)))
    except (TypeError, ValueError):
        return DEFAULT_REST_TIMEOUT_MINUTES


def root_dir() -> Path:
    return room.state_dir() / "projects"


def records_path() -> Path:
    return root_dir() / "rooms.json"


def project_dir(project_id: str) -> Path:
    room.project_room_name(project_id)
    return root_dir() / project_id


def handoff_path(project_id: str) -> Path:
    return project_dir(project_id) / "handoff.md"


def inbox_path(project_id: str) -> Path:
    return project_dir(project_id) / "inbox.jsonl"


def questions_path(project_id: str) -> Path:
    return project_dir(project_id) / "questions.json"


def briefs_dir(project_id: str) -> Path:
    return project_dir(project_id) / "briefs"


def _ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass


def _atomic_write(path: Path, text: str) -> None:
    _ensure_dir(path.parent)
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as fh:
        tmp = Path(fh.name)
        try:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
            os.chmod(tmp, 0o600)
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


@contextmanager
def _locked(name: str):
    root = root_dir()
    _ensure_dir(root)
    with (root / f"{name}.lock").open("a", encoding="utf-8") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        yield


def _read_records_unlocked() -> dict[str, dict[str, Any]]:
    try:
        data = json.loads(records_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, dict)}


def _save_records_unlocked(records: dict[str, dict[str, Any]]) -> None:
    _atomic_write(records_path(), json.dumps(records, ensure_ascii=False, indent=2) + "\n")


def read_records() -> dict[str, dict[str, Any]]:
    return _read_records_unlocked()


def _parse_iso(raw: Any) -> float | None:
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


def _now_iso(ts: float | None = None) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts if ts is not None else time.time()))


def lookup_project(project_id: str) -> dict[str, Any] | None:
    """Read project metadata from TaskBoard read-only reader without mutating DB."""
    if not room.PROJECT_ID_RE.fullmatch(project_id or ""):
        return None
    try:
        from .board import reader
        snap = reader.read_board()
        for proj in snap.get("projects") or []:
            if isinstance(proj, dict) and proj.get("id") == project_id:
                return proj
    except Exception:  # noqa: BLE001
        return None
    return None


def _project_name(project_id: str, meta: dict[str, Any] | None = None) -> str:
    info = meta if meta is not None else lookup_project(project_id)
    name = str((info or {}).get("name") or "").strip()
    return name or project_id


def ensure_handoff(project_id: str, name: str | None = None) -> Path:
    path = handoff_path(project_id)
    _ensure_dir(path.parent)
    _ensure_dir(briefs_dir(project_id))
    if not path.exists():
        _atomic_write(path, HANDOFF_TEMPLATE.format(name=name or _project_name(project_id)))
    return path


def _read_inbox_unlocked(project_id: str) -> list[dict[str, Any]]:
    path = inbox_path(project_id)
    if not path.is_file():
        return []
    items = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, dict) and obj.get("id"):
            items.append(obj)
    return items


def _save_inbox_unlocked(project_id: str, items: list[dict[str, Any]]) -> None:
    body = "".join(json.dumps(it, ensure_ascii=False) + "\n" for it in items)
    _atomic_write(inbox_path(project_id), body)


def enqueue_inbox(project_id: str, item_id: str, kind: str, payload: dict[str, Any] | None = None, *, ts: float | None = None) -> bool:
    """Idempotently append an item to a project's inbox.jsonl."""
    room.project_room_name(project_id)
    if not item_id or not kind:
        raise ValueError("inbox item requires id and kind")
    with _locked(f"inbox-{project_id}"):
        items = _read_inbox_unlocked(project_id)
        if any(it.get("id") == item_id for it in items):
            return False
        entry: dict[str, Any] = {
            "id": str(item_id),
            "kind": str(kind),
            "ts": _now_iso(ts),
            "delivered_at": "",
        }
        if payload:
            entry["payload"] = payload
        items.append(entry)
        _save_inbox_unlocked(project_id, items)
        return True


def pending_inbox(project_id: str) -> list[dict[str, Any]]:
    with _locked(f"inbox-{project_id}"):
        return [it for it in _read_inbox_unlocked(project_id) if not it.get("delivered_at")]


def mark_delivered(project_id: str, item_ids: list[str], *, ts: float | None = None) -> int:
    wanted = set(item_ids)
    if not wanted:
        return 0
    stamp = _now_iso(ts)
    count = 0
    with _locked(f"inbox-{project_id}"):
        items = _read_inbox_unlocked(project_id)
        for it in items:
            if it.get("id") in wanted and not it.get("delivered_at"):
                it["delivered_at"] = stamp
                count += 1
        if count:
            _save_inbox_unlocked(project_id, items)
    return count


def read_questions(project_id: str) -> list[dict[str, Any]]:
    path = questions_path(project_id)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [q for q in data if isinstance(q, dict) and q.get("id")] if isinstance(data, list) else []


def save_questions(project_id: str, items: list[dict[str, Any]]) -> None:
    _atomic_write(questions_path(project_id), json.dumps(items, ensure_ascii=False, indent=2) + "\n")


def open_questions(project_id: str) -> list[dict[str, Any]]:
    return [q for q in read_questions(project_id) if not q.get("answer") and not q.get("escalated_at")]


def default_client() -> str:
    configured = str(_cfg().get("client") or "").strip()
    avail = set(room.available_clients())
    if configured and configured in avail:
        return configured
    for cand in ("claude", "codex", "agy"):
        if cand in avail:
            return cand
    return "claude"


def _live_sessions_map() -> dict[str, dict[str, Any]]:
    try:
        rows = room.sessions()
    except (OSError, room.RoomError):
        return {}
    return {r["name"]: r for r in rows if r.get("name")}


def compute_state(project_id: str, *, records: dict[str, dict[str, Any]] | None = None, live: dict[str, dict[str, Any]] | None = None) -> str:
    recs = records if records is not None else read_records()
    if project_id not in recs:
        return ""
    rname = room.project_room_name(project_id)
    sessions_map = live if live is not None else _live_sessions_map()
    if rname not in sessions_map:
        return "resting"
    return "awake" if room.is_ready_for_input(rname) else "starting"


def _open_remind_count(rname: str) -> int:
    try:
        asks = ask_store.read_raw_asks()
    except Exception:  # noqa: BLE001
        return 0
    return sum(1 for a in asks if isinstance(a, dict) and a.get("room") == rname and ask_store.kind_of(a) == "ask")


def _room_idle_seconds(rname: str, sess: dict[str, Any], now: float) -> float:
    idle_s = 0.0
    try:
        st = chat.room_status(rname)
        mtime = st.get("log_mtime")
        if isinstance(mtime, (int, float)) and mtime > 0:
            idle_s = max(0.0, now - float(mtime))
    except Exception:  # noqa: BLE001
        pass
    if idle_s == 0.0:
        try:
            created = float(sess.get("created") or 0)
            if created > 0:
                idle_s = max(0.0, now - created)
        except (TypeError, ValueError):
            pass
    return idle_s


def may_rest(project_id: str, *, live: dict[str, dict[str, Any]] | None = None) -> bool:
    rname = room.project_room_name(project_id)
    sessions_map = live if live is not None else _live_sessions_map()
    if rname not in sessions_map:
        return False
    try:
        st = chat.room_status(rname)
        if st.get("open_turn") or st.get("pending_action"):
            return False
    except Exception:  # noqa: BLE001
        return False
    try:
        if room.classify(rname) == "working":
            return False
    except Exception:  # noqa: BLE001
        return False
    try:
        if idle_handover.room_has_active_timer(rname):
            return False
    except Exception:  # noqa: BLE001
        pass
    if pending_inbox(project_id):
        return False
    if open_questions(project_id):
        return False
    if _open_remind_count(rname) > 0:
        return False
    return True


def _format_wake_line(project_id: str) -> str:
    return f"[roomdeck->pj] WAKE {project_id} read {handoff_path(project_id)} and {inbox_path(project_id)}"


def deliver_wake(project_id: str, *, deliver_fn=None) -> bool:
    """Send WAKE line if room is ready and mark pending inbox items delivered on success."""
    rname = room.project_room_name(project_id)
    items = pending_inbox(project_id)
    if not items:
        return False
    send = deliver_fn or topics._deliver_line
    line = _format_wake_line(project_id)
    if not send(rname, line):
        return False
    mark_delivered(project_id, [str(it["id"]) for it in items])
    return True


def deliver_pending_wakes(*, deliver_fn=None) -> list[str]:
    woken = []
    recs = read_records()
    live = _live_sessions_map()
    for pid in sorted(recs):
        rname = room.project_room_name(pid)
        if rname not in live:
            continue
        if not pending_inbox(pid):
            continue
        if deliver_wake(pid, deliver_fn=deliver_fn):
            woken.append(pid)
    return woken


def _work_dir_for(meta: dict[str, Any] | None) -> str:
    raw = str((meta or {}).get("work_dir") or "").strip()
    if raw and os.path.isabs(raw) and os.path.isdir(raw):
        return os.path.realpath(raw)
    return str(Path.home())


def _evict_longest_idle(exclude_id: str, now: float) -> str | None:
    recs = read_records()
    live = _live_sessions_map()
    candidates: list[tuple[float, str]] = []
    for pid, rec in recs.items():
        if pid == exclude_id:
            continue
        rname = room.project_room_name(pid)
        if rname not in live:
            continue
        if rec.get("rest_requested_at"):
            continue
        if not may_rest(pid, live=live):
            continue
        idle_s = _room_idle_seconds(rname, live[rname], now)
        candidates.append((idle_s, pid))
    if not candidates:
        return None
    candidates.sort(reverse=True)
    victim = candidates[0][1]
    request_rest(victim, now=now)
    return victim


def wake(project_id: str, *, reason: str = "manual", client: str | None = None, by_user: bool = False, now: float | None = None) -> dict[str, Any]:
    """Open (or reuse) a project room, ensure its handoff note, and deliver pending wakes."""
    rname = room.project_room_name(project_id)
    ts = time.time() if now is None else float(now)
    meta = lookup_project(project_id)
    if meta and meta.get("archived"):
        return {"status": "archived", "project": project_id, "room": rname}
    pname = _project_name(project_id, meta)
    hpath = ensure_handoff(project_id, pname)

    with _locked("rooms"):
        records = _read_records_unlocked()
        live = _live_sessions_map()
        already_open = rname in live
        rec = dict(records.get(project_id) or {"project_id": project_id})
        chosen_client = client or str(rec.get("client") or "") or default_client()

        if not already_open and not by_user:
            active_count = sum(
                1 for pid in records
                if room.project_room_name(pid) in live
            )
            if active_count >= max_awake():
                evicted = _evict_longest_idle(project_id, ts)
                rec["last_error"] = "max_awake"
                records[project_id] = rec
                _save_records_unlocked(records)
                return {
                    "status": "deferred",
                    "reason": "max_awake",
                    "project": project_id,
                    "room": rname,
                    "evicted": evicted,
                }

        if not already_open:
            try:
                room.open_room(chosen_client, _work_dir_for(meta), name=pname, role="project", project_id=project_id)
            except room.RoomError as exc:
                if "already open" not in str(exc):
                    rec["last_error"] = str(exc)
                    records[project_id] = rec
                    _save_records_unlocked(records)
                    return {"status": "error", "error": str(exc), "project": project_id, "room": rname}
            live = _live_sessions_map()

        sess = live.get(rname) or {}
        rec.update({
            "project_id": project_id,
            "client": chosen_client,
            "room_id": str(sess.get("id") or rec.get("room_id") or ""),
            "last_woken_at": _now_iso(ts),
            "rest_requested_at": "",
            "last_error": "",
        })
        records[project_id] = rec
        _save_records_unlocked(records)

    delivered = deliver_wake(project_id)
    return {
        "status": "ok",
        "project": project_id,
        "room": rname,
        "handoff": str(hpath),
        "already_open": already_open,
        "delivered": delivered,
        "reason": reason,
    }


def request_rest(project_id: str, *, now: float | None = None, deliver_fn=None) -> dict[str, Any]:
    rname = room.project_room_name(project_id)
    ts = time.time() if now is None else float(now)
    stamp = _now_iso(ts)
    with _locked("rooms"):
        records = _read_records_unlocked()
        if project_id not in records:
            return {"status": "missing", "project": project_id}
        records[project_id]["rest_requested_at"] = stamp
        _save_records_unlocked(records)
    send = deliver_fn or topics._deliver_line
    line = f"REST {project_id}: update {handoff_path(project_id)}"
    sent = bool(send(rname, line))
    return {"status": "requested", "project": project_id, "room": rname, "sent": sent, "requested_at": stamp}


def _append_fallback_block(project_id: str, ts: float) -> None:
    hpath = ensure_handoff(project_id)
    stamp = _now_iso(ts)
    block = f"\n\n{AUTO_REST_MARKER}\n## Auto-rest note ({stamp})\nRoom closed without handoff update after timeout.\n"
    with open(hpath, "a", encoding="utf-8") as fh:
        fh.write(block)


def _close_project_room(project_id: str) -> bool:
    rname = room.project_room_name(project_id)
    if room.tmux("has-session", "-t", f"={rname}").returncode != 0:
        return False
    try:
        room.close_room(rname, force=True)
        return True
    except room.RoomError as exc:
        log.warning("failed to close project room %s: %s", rname, exc)
        return False


def _escalate_open_questions(project_id: str) -> int:
    import uuid
    count = 0
    items = read_questions(project_id)
    rname = room.project_room_name(project_id)
    path = ask_store.asks_path()
    new_asks: list[dict[str, Any]] = []
    changed = False
    for q in items:
        if q.get("answer") or q.get("escalated_at"):
            continue
        new_asks.append({
            "id": f"ask-{uuid.uuid4().hex[:8]}",
            "kind": "ask",
            "text": str(q.get("text") or ""),
            "room": rname,
            "from": str(q.get("room") or rname),
            "case": _project_name(project_id),
            "session_ref": str(q.get("session_ref") or ""),
            "source_task_id": str(q.get("job_key") or ""),
            "created_at": ask_store.now_iso(),
        })
        q["escalated_at"] = _now_iso()
        changed = True
        count += 1
    if new_asks:
        def append():
            existing = ask_store.read_raw_asks(path)
            existing.extend(new_asks)
            ask_store.save_asks(existing, path)
        ask_store.with_asks_lock(path, append)
    if changed:
        save_questions(project_id, items)
    return count


def rest(project_id: str | None = None, *, all_projects: bool = False, escalate_questions: bool = False) -> dict[str, Any]:
    targets = sorted(read_records()) if all_projects else ([project_id] if project_id else [])
    closed = []
    escalated = 0
    for pid in targets:
        if not pid:
            continue
        room.project_room_name(pid)
        if escalate_questions or all_projects:
            escalated += _escalate_open_questions(pid)
        with _locked("rooms"):
            records = _read_records_unlocked()
            if pid in records:
                records[pid]["rest_requested_at"] = ""
                _save_records_unlocked(records)
        if _close_project_room(pid):
            closed.append(pid)
    return {"status": "ok", "closed": closed, "escalated": escalated}


def rest_step(*, now: float | None = None, deliver_fn=None) -> dict[str, Any]:
    """Advance idle rest requests and close rooms once handoff is updated or timed out."""
    ts = time.time() if now is None else float(now)
    idle_limit_s = idle_minutes() * 60
    timeout_s = rest_timeout_minutes() * 60
    live = _live_sessions_map()
    requested: list[str] = []
    cancelled: list[str] = []
    closed: list[str] = []

    for pid in sorted(read_records()):
        rname = room.project_room_name(pid)
        if rname not in live:
            continue
        rec = read_records().get(pid) or {}
        req_ts = _parse_iso(rec.get("rest_requested_at"))
        if req_ts is not None:
            if pending_inbox(pid) or open_questions(pid) or _open_remind_count(rname) > 0:
                with _locked("rooms"):
                    records = _read_records_unlocked()
                    if pid in records:
                        records[pid]["rest_requested_at"] = ""
                        _save_records_unlocked(records)
                cancelled.append(pid)
                continue
            hpath = handoff_path(pid)
            updated = hpath.is_file() and hpath.stat().st_mtime > req_ts
            turn_open = False
            try:
                turn_open = bool(chat.room_status(rname).get("open_turn"))
            except Exception:  # noqa: BLE001
                pass
            if updated and not turn_open:
                if _close_project_room(pid):
                    with _locked("rooms"):
                        records = _read_records_unlocked()
                        if pid in records:
                            records[pid]["rest_requested_at"] = ""
                            _save_records_unlocked(records)
                    closed.append(pid)
                continue
            if (ts - req_ts) >= timeout_s and not turn_open:
                _append_fallback_block(pid, ts)
                if _close_project_room(pid):
                    with _locked("rooms"):
                        records = _read_records_unlocked()
                        if pid in records:
                            records[pid]["rest_requested_at"] = ""
                            _save_records_unlocked(records)
                    closed.append(pid)
                continue
            continue

        if not may_rest(pid, live=live):
            continue
        if _room_idle_seconds(rname, live[rname], ts) >= idle_limit_s:
            request_rest(pid, now=ts, deliver_fn=deliver_fn)
            requested.append(pid)

    return {"requested": requested, "cancelled": cancelled, "closed": closed}


def _find_question(question_id: str) -> tuple[str | None, list[dict[str, Any]], int]:
    root = root_dir()
    if not root.is_dir():
        return None, [], -1
    for entry in sorted(root.iterdir()):
        if not entry.is_dir() or not room.PROJECT_ID_RE.fullmatch(entry.name):
            continue
        items = read_questions(entry.name)
        for idx, q in enumerate(items):
            if q.get("id") == question_id:
                return entry.name, items, idx
    return None, [], -1


def _create_remind_for_question(project_id: str, q: dict[str, Any]) -> str:
    import uuid
    rname = room.project_room_name(project_id)
    ask_id = f"ask-{uuid.uuid4().hex[:8]}"
    path = ask_store.asks_path()
    entry = {
        "id": ask_id,
        "kind": "ask",
        "text": str(q.get("text") or ""),
        "room": rname,
        "from": str(q.get("room") or rname),
        "case": str(q.get("case") or _project_name(project_id)),
        "session_ref": str(q.get("session_ref") or ""),
        "source_task_id": str(q.get("job_key") or ""),
        "created_at": ask_store.now_iso(),
    }

    def append():
        existing = ask_store.read_raw_asks(path)
        existing.append(entry)
        ask_store.save_asks(existing, path)

    ask_store.with_asks_lock(path, append)
    return ask_id


def submit_question(
    project_id: str,
    *,
    job_key: str,
    source_room: str,
    session_ref: str,
    text: str,
    case: str = "",
    ts: float | None = None,
    wake_room: bool = True,
) -> dict[str, Any]:
    import uuid
    room.project_room_name(project_id)
    qid = f"q-{uuid.uuid4().hex[:8]}"
    stamp = _now_iso(ts)
    record = {
        "id": qid,
        "job_key": str(job_key or ""),
        "room": str(source_room or ""),
        "session_ref": str(session_ref or ""),
        "text": str(text or ""),
        "case": str(case or ""),
        "created_at": stamp,
        "answer": "",
        "answered_at": "",
        "escalated_at": "",
    }
    with _locked(f"questions-{project_id}"):
        items = read_questions(project_id)
        items.append(record)
        save_questions(project_id, items)
    enqueue_inbox(project_id, f"q-{qid}", "question", {"id": qid, "job_key": job_key, "room": source_room, "text": text}, ts=ts)
    if wake_room:
        wake(project_id, reason=f"question:{qid}", now=ts)
    return record


def answer_question(question_id: str, answer_text: str, *, deliver_fn=None, ts: float | None = None) -> dict[str, Any]:
    from . import conductor_notices
    cleaned = " ".join(str(answer_text or "").split()).strip()
    if not cleaned:
        raise ValueError("answer text is required")
    pid, items, idx = _find_question(question_id)
    if not pid or idx < 0:
        raise ValueError(f"question not found: {question_id}")
    with _locked(f"questions-{pid}"):
        items = read_questions(pid)
        idx = next((i for i, it in enumerate(items) if it.get("id") == question_id), -1)
        if idx < 0:
            raise ValueError(f"question not found: {question_id}")
        q = items[idx]
        q["answer"] = cleaned
        q["answered_at"] = _now_iso(ts)
        save_questions(pid, items)

    target_room = str(q.get("room") or "").strip()
    expected_ref = str(q.get("session_ref") or "").strip()
    job_key = str(q.get("job_key") or "").strip()
    line = f"[pj->worker] ANSWER {question_id} {cleaned}"

    same_live_room = False
    if target_room and room.is_room(target_room) and room.tmux("has-session", "-t", f"={target_room}").returncode == 0:
        if expected_ref:
            same_live_room = (room.session_ref(target_room) == expected_ref)
        else:
            same_live_room = False

    if same_live_room:
        send = deliver_fn or topics._deliver_line
        if send(target_room, line):
            return {"status": "sent", "id": question_id, "project": pid, "room": target_room}
        topics.enqueue_outbox(f"ans-{question_id}", target_room, line, session_ref=expected_ref, ts=ts)
        return {"status": "queued", "id": question_id, "project": pid, "room": target_room}

    # Worker room closed or reused: look up strictly by stored job_key, never room name.
    traffic = topics.read_json(topics.folder() / "traffic", {})
    job = traffic.get(job_key) if (job_key and isinstance(traffic, dict)) else None
    if isinstance(job, dict) and job.get("state") == "hold" and job.get("handover_path"):
        hpath = Path(str(job["handover_path"]))
        block = f"\n\n<!-- roomdeck:question-answer {question_id} -->\n## Answer to {question_id} ({_now_iso(ts)})\n{cleaned}\n"
        try:
            hpath.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            with open(hpath, "a", encoding="utf-8") as fh:
                fh.write(block)
        except OSError as exc:
            log.warning("failed to append answer to handover %s: %s", hpath, exc)
        conductor_notices.enqueue_or_deliver(
            room.project_room_name(pid),
            "RPT",
            job_key,
            f"RESUME-ANSWER {job_key} question={question_id} handover={hpath}",
            deliver_fn=lambda msg: (deliver_fn or topics._deliver_line)(room.CONDUCTOR, msg),
        )
        return {"status": "handover", "id": question_id, "project": pid, "job_key": job_key, "handover": str(hpath)}

    conductor_notices.enqueue_or_deliver(
        room.project_room_name(pid),
        "RPT",
        job_key or question_id,
        f"ANSWER-UNROUTED {question_id} job={job_key}",
        deliver_fn=lambda msg: (deliver_fn or topics._deliver_line)(room.CONDUCTOR, msg),
    )
    return {"status": "unrouted", "id": question_id, "project": pid, "job_key": job_key}


def escalate_question(question_id: str, *, ts: float | None = None) -> dict[str, Any]:
    pid, items, idx = _find_question(question_id)
    if not pid or idx < 0:
        raise ValueError(f"question not found: {question_id}")
    with _locked(f"questions-{pid}"):
        items = read_questions(pid)
        idx = next((i for i, it in enumerate(items) if it.get("id") == question_id), -1)
        if idx < 0:
            raise ValueError(f"question not found: {question_id}")
        q = items[idx]
        if q.get("escalated_at"):
            return {"status": "already_escalated", "id": question_id, "project": pid, "ask_id": q.get("ask_id", "")}
        ask_id = _create_remind_for_question(pid, q)
        q["escalated_at"] = _now_iso(ts)
        q["ask_id"] = ask_id
        save_questions(pid, items)
    return {"status": "escalated", "id": question_id, "project": pid, "ask_id": ask_id}


def _create_board_task_if_possible(project_id: str, title: str) -> str:
    if not board.is_enabled():
        return ""
    try:
        from .board import store
        created = store.create_task(title=title, project_id=project_id)
        if isinstance(created, dict):
            return str(created.get("id") or "")
        return str(created or "")
    except Exception:  # noqa: BLE001
        return ""


def assign(ticket_id: str, *, wake_room: bool = True, now: float | None = None) -> dict[str, Any]:
    """Conductor accepts a PASS ticket, optionally links a TaskBoard task, and wakes the project."""
    ticket = topics.record(ticket_id)
    if not ticket or ticket.get("action") != "pass":
        raise ValueError(f"invalid ticket id: {ticket_id}")
    topics.accept(ticket_id)
    ticket = topics.record(ticket_id) or ticket
    pid = str(ticket.get("project") or "").strip()
    if not pid or not room.PROJECT_ID_RE.fullmatch(pid):
        return {"status": "direct", "ticket": ticket_id, "reason": "no_project"}
    meta = lookup_project(pid)
    if meta is None:
        return {"status": "direct", "ticket": ticket_id, "project": pid, "reason": "unknown_project"}
    if meta.get("archived"):
        return {"status": "direct", "ticket": ticket_id, "project": pid, "reason": "archived_project"}

    with topics.locked("operations"):
        current = topics.record(ticket_id) or ticket
        board_task = str(current.get("board_task") or "").strip()
        if not board_task:
            out_title = str((current.get("body") or {}).get("OUT") or ticket_id).strip()
            board_task = _create_board_task_if_possible(pid, out_title)
            if board_task:
                current["board_task"] = board_task
        current["assigned_project"] = pid
        topics.save(current)

    msg_path = str(topics.folder() / f"{ticket_id}.msg")
    enqueue_inbox(
        pid,
        f"pass-{ticket_id}",
        "pass",
        {
            "ticket": ticket_id,
            "msg": msg_path,
            "board_task": board_task,
            "out": str((ticket.get("body") or {}).get("OUT") or ""),
        },
        ts=now,
    )
    wake_res = wake(pid, reason=f"assign:{ticket_id}", now=now) if wake_room else {"status": "skipped"}
    topics.refresh_card()
    return {
        "status": "assigned",
        "ticket": ticket_id,
        "project": pid,
        "board_task": board_task,
        "wake": wake_res,
    }


def finish(ticket_id: str, *, now: float | None = None) -> dict[str, Any]:
    """Mark a project-owned PASS ticket done so it no longer appears in Active."""
    with topics.locked("operations"):
        ticket = topics.record(ticket_id)
        if not ticket or ticket.get("action") != "pass":
            raise ValueError(f"invalid ticket id: {ticket_id}")
        ticket["state"] = "done"
        ticket["finished_at"] = _now_iso(now)
        topics.save(ticket)
    topics.refresh_card()
    return {"status": "done", "ticket": ticket_id, "project": str(ticket.get("project") or "")}


def request_worker(project_id: str, job_key: str, brief_file: str, *, deliver_fn=None) -> dict[str, Any]:
    """Store a worker brief under the project's briefs/ dir and ask Conductor to open a worker."""
    from . import conductor_notices
    room.project_room_name(project_id)
    cleaned_key = str(job_key or "").strip()
    if not cleaned_key or "/" in cleaned_key or ".." in cleaned_key:
        raise ValueError(f"invalid job key: {job_key!r}")
    src = Path(brief_file)
    if not src.is_file():
        raise ValueError(f"brief file not found: {brief_file}")
    dest_dir = briefs_dir(project_id)
    _ensure_dir(dest_dir)
    dest = dest_dir / f"{cleaned_key}.md"
    _atomic_write(dest, src.read_text(encoding="utf-8"))
    summary = f"WORKER-REQ {project_id} key={cleaned_key} brief={dest}"
    conductor_notices.enqueue_or_deliver(
        room.project_room_name(project_id),
        "RPT",
        cleaned_key,
        summary,
        deliver_fn=lambda msg: (deliver_fn or topics._deliver_line)(room.CONDUCTOR, msg),
    )
    return {"status": "requested", "project": project_id, "key": cleaned_key, "brief": str(dest)}


def _escalate_timeouts(*, now: float, deliver_fn=None) -> dict[str, Any]:
    from . import conductor_notices
    timeout_s = DEFAULT_ESCALATION_TIMEOUT_MINUTES * 60
    escalated_questions: list[str] = []
    escalated_inbox: list[str] = []
    root = root_dir()
    if not root.is_dir():
        return {"questions": escalated_questions, "inbox": escalated_inbox}
    for entry in sorted(root.iterdir()):
        if not entry.is_dir() or not room.PROJECT_ID_RE.fullmatch(entry.name):
            continue
        pid = entry.name
        # 1. Unanswered worker questions past timeout -> Remind.
        for q in list(open_questions(pid)):
            q_ts = _parse_iso(q.get("created_at"))
            if q_ts is not None and (now - q_ts) >= timeout_s:
                escalate_question(str(q["id"]), ts=now)
                escalated_questions.append(str(q["id"]))
        # 2. Undelivered inbox items past timeout -> forward to Conductor so nothing is dropped.
        with _locked(f"inbox-{pid}"):
            items = _read_inbox_unlocked(pid)
            changed = False
            for it in items:
                if it.get("delivered_at") or it.get("escalated_at"):
                    continue
                it_ts = _parse_iso(it.get("ts"))
                if it_ts is not None and (now - it_ts) >= timeout_s:
                    it["escalated_at"] = _now_iso(now)
                    changed = True
                    escalated_inbox.append(f"{pid}:{it['id']}")
                    conductor_notices.enqueue_or_deliver(
                        room.project_room_name(pid),
                        "RPT",
                        str(it.get("id") or "inbox"),
                        f"PROJECT-UNREACHABLE {pid} item={it.get('id')} kind={it.get('kind')} reason=timeout",
                        deliver_fn=lambda msg: (deliver_fn or topics._deliver_line)(room.CONDUCTOR, msg),
                    )
            if changed:
                _save_inbox_unlocked(pid, items)
    return {"questions": escalated_questions, "inbox": escalated_inbox}


def tick(*, now: float | None = None) -> dict[str, Any]:
    """Periodic maintenance hook called from conductor_step.maintenance_tick."""
    if not is_enabled():
        return {"status": "disabled"}
    ts = time.time() if now is None else float(now)
    woken = deliver_pending_wakes()
    timeouts = _escalate_timeouts(now=ts)
    rest_res = rest_step(now=ts)
    return {"status": "ok", "woken": woken, "timeouts": timeouts, "rest": rest_res}


def list_rooms() -> list[dict[str, Any]]:
    """Return UI-safe summaries of known project rooms (no paths or text)."""
    records = read_records()
    if not records:
        return []
    live = _live_sessions_map()
    out = []
    for pid in sorted(records):
        rec = records[pid]
        rname = room.project_room_name(pid)
        state = compute_state(pid, records=records, live=live)
        meta = lookup_project(pid)
        out.append({
            "project": pid,
            "room": rname,
            "name": _project_name(pid, meta),
            "state": state,
            "client": str(rec.get("client") or ""),
            "queued": len(pending_inbox(pid)),
            "questions": len(open_questions(pid)),
        })
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="roomdeck-project")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_ls = sub.add_parser("ls")
    p_ls.add_argument("--json", action="store_true")
    p_wake = sub.add_parser("wake")
    p_wake.add_argument("project")
    p_wake.add_argument("--client")
    p_rest = sub.add_parser("rest")
    p_rest.add_argument("project", nargs="?")
    p_rest.add_argument("--all", action="store_true")
    p_assign = sub.add_parser("assign")
    p_assign.add_argument("ticket")
    p_finish = sub.add_parser("finish")
    p_finish.add_argument("ticket")
    p_req = sub.add_parser("request-worker")
    p_req.add_argument("project")
    p_req.add_argument("--key", required=True)
    p_req.add_argument("--brief", required=True)
    p_ans = sub.add_parser("answer")
    p_ans.add_argument("question")
    p_ans.add_argument("text")
    p_esc = sub.add_parser("escalate")
    p_esc.add_argument("question")
    args = parser.parse_args(argv)

    try:
        if args.cmd == "ls":
            rows = list_rooms()
            if args.json:
                print(json.dumps(rows, ensure_ascii=False))
            else:
                for r in rows:
                    print(f"{r['project']}\t{r['state']}\t{r['name']}")
            return 0
        if args.cmd == "wake":
            res = wake(args.project, client=args.client, by_user=True)
            print(json.dumps(res, ensure_ascii=False))
            return 0 if res.get("status") in ("ok", "deferred") else 1
        if args.cmd == "rest":
            if not args.all and not args.project:
                parser.error("specify a project id or --all")
            res = rest(args.project, all_projects=args.all)
            print(json.dumps(res, ensure_ascii=False))
            return 0
        if args.cmd == "assign":
            res = assign(args.ticket)
            print(json.dumps(res, ensure_ascii=False))
            return 0
        if args.cmd == "finish":
            res = finish(args.ticket)
            print(json.dumps(res, ensure_ascii=False))
            return 0
        if args.cmd == "request-worker":
            res = request_worker(args.project, args.key, args.brief)
            print(json.dumps(res, ensure_ascii=False))
            return 0
        if args.cmd == "answer":
            res = answer_question(args.question, args.text)
            print(json.dumps(res, ensure_ascii=False))
            return 0
        if args.cmd == "escalate":
            res = escalate_question(args.question)
            print(json.dumps(res, ensure_ascii=False))
            return 0
    except (room.RoomError, ValueError) as exc:
        print(f"roomdeck-project: {exc}", file=sys.stderr)
        return getattr(exc, "code", 1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
