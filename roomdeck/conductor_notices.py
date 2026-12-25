"""Batch non-urgent conductor notices over a configurable time window (default OFF).

Urgent notices (ASK escalations, alerts, PASS tickets, explicit urgent=True) flush
immediately together with any held notices. Pending notices are persisted atomically
in state_dir()/topics/pending-notices.json so restarts never lose or duplicate them.
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Callable

from . import room

DEFAULT_WINDOW_S = 180
URGENT_KINDS = frozenset({"ASK", "ALERT", "PASS", "USER"})
_URGENT_SUMMARY_RE = re.compile(r"(?:^|\s)(?:ruling=ASK(?::|\b)|ASK:|ALERT:|STALL\b|URGENT\b)", re.IGNORECASE)


def queue_path() -> Path:
    return room.state_dir() / "topics" / "pending-notices.json"


def window_seconds() -> int:
    """Configured batch window in seconds; 0 (default) disables batching."""
    env_val = os.environ.get("ROOMDECK_NOTICE_WINDOW_SECONDS", "").strip()
    if env_val:
        try:
            return max(0, int(env_val))
        except ValueError:
            return 0
    cfg = room.config().get("conductor")
    if isinstance(cfg, dict):
        raw = cfg.get("notice_window_seconds", 0)
        try:
            return max(0, int(raw))
        except (TypeError, ValueError):
            return 0
    return 0


def notice_may_wait(item: dict[str, Any]) -> bool:
    if item.get("urgent"):
        return False
    kind = str(item.get("kind") or "").strip().upper()
    if kind in URGENT_KINDS:
        return False
    summary = str(item.get("summary") or "")
    if _URGENT_SUMMARY_RE.search(summary):
        return False
    return True


def _with_lock(path: Path, fn):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(path.with_suffix(".lock"), "w", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return fn()


def _read_raw(path: Path) -> list[dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [r for r in data if isinstance(r, dict)] if isinstance(data, list) else []


def _save_raw(path: Path, items: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as fh:
        json.dump(items, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def pending_notices(path: Path | None = None) -> list[dict[str, Any]]:
    return _read_raw(path or queue_path())


def format_bundle(items: list[dict[str, Any]]) -> str:
    if len(items) == 1:
        it = items[0]
        src = it.get("room") or "room"
        kind = it.get("kind") or "RPT"
        key = it.get("key") or ""
        summary = it.get("summary") or ""
        return f"[{src}->conductor] {kind} {key} {summary}".strip()
    parts = []
    for it in items:
        src = it.get("room") or "room"
        kind = it.get("kind") or "RPT"
        key = it.get("key") or ""
        summary = it.get("summary") or ""
        parts.append(f"{src} {kind} {key} {summary}".strip())
    return f"[roomdeck->conductor] NOTICES ({len(items)}): " + " | ".join(parts)


def is_due(items: list[dict[str, Any]], now: float, window_s: int) -> bool:
    if not items:
        return False
    if window_s <= 0:
        return True
    if any(not notice_may_wait(it) for it in items):
        return True
    stamps = [float(it["ts"]) for it in items if isinstance(it.get("ts"), (int, float))]
    if not stamps:
        return True
    return (now - min(stamps)) >= float(window_s)


def enqueue_or_deliver(
    source_room: str,
    kind: str,
    key: str,
    summary: str,
    *,
    deliver_fn: Callable[[str], bool],
    urgent: bool = False,
    window_s: int | None = None,
    now: float | None = None,
    path: Path | None = None,
) -> dict[str, Any]:
    """Queue a notice and deliver immediately if batching is off, urgent, or window elapsed."""
    target = path or queue_path()
    win = window_seconds() if window_s is None else max(0, int(window_s))
    ts = time.time() if now is None else float(now)
    entry = {
        "room": source_room,
        "kind": kind,
        "key": key,
        "summary": summary,
        "urgent": bool(urgent),
        "ts": ts,
    }

    def work():
        items = _read_raw(target)
        items.append(entry)
        if not is_due(items, ts, win):
            _save_raw(target, items)
            return {"status": "held", "count": len(items)}
        line = format_bundle(items)
        if deliver_fn(line):
            _save_raw(target, [])
            return {"status": "sent", "count": len(items), "line": line}
        _save_raw(target, items)
        return {"status": "not_submitted", "count": len(items)}

    return _with_lock(target, work)


def flush_due(
    deliver_fn: Callable[[str], bool],
    *,
    window_s: int | None = None,
    now: float | None = None,
    force: bool = False,
    path: Path | None = None,
) -> dict[str, Any]:
    """Flush queued notices when the batch window has elapsed (or urgent/forced)."""
    target = path or queue_path()
    win = window_seconds() if window_s is None else max(0, int(window_s))
    ts = time.time() if now is None else float(now)

    def work():
        items = _read_raw(target)
        if not items:
            return {"status": "empty", "count": 0}
        if not force and not is_due(items, ts, win):
            return {"status": "held", "count": len(items)}
        line = format_bundle(items)
        if deliver_fn(line):
            _save_raw(target, [])
            return {"status": "sent", "count": len(items), "line": line}
        return {"status": "not_submitted", "count": len(items)}

    return _with_lock(target, work)
