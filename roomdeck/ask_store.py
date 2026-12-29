#!/usr/bin/env python3
"""Shared storage helpers for the RoomDeck Remind queue (asks.json)."""

from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import time
import uuid

KINDS = ("ask", "proposal", "notice")
PROPOSAL_DECISIONS = ("approve_rec", "dismiss")
NOTICE_DECISIONS = ("seen",)
SURFACE_COOLDOWN_S = 4 * 3600
DISMISS_DEDUP_S = 24 * 3600
DEFAULT_PROPOSAL_CHOICES = [
    {"id": "approve_rec", "label": "Proceed with recommended", "style": "primary"},
    {"id": "dismiss", "label": "Alternative / Dismiss", "style": "secondary"},
]


def asks_path() -> Path:
    default = Path(os.environ.get("ROOMDECK_STATE") or Path.home() / ".local/state/roomdeck") / "asks.json"
    return Path(os.environ.get("ROOMDECK_ASKS_PATH") or default)


def proposal_log_path() -> Path:
    return asks_path().with_name("proposal-decisions.jsonl")


def read_raw_asks(path: Path | None = None) -> list[dict]:
    target = path or asks_path()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [r for r in data if isinstance(r, dict) and r.get("id")] if isinstance(data, list) else []


def save_asks(items: list[dict], path: Path | None = None) -> None:
    target = path or asks_path()
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = target.with_suffix(f".{os.getpid()}.tmp")
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as out:
        json.dump(items, out, ensure_ascii=False, indent=2)
    os.replace(tmp, target)


def with_asks_lock(path: Path, fn):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(path.with_suffix(".lock"), "w", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return fn()


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _epoch(ts) -> float | None:
    if not isinstance(ts, str) or not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def kind_of(item: dict) -> str:
    raw = item.get("kind")
    if raw == "notice" or item.get("next_action") == "none":
        return "notice"
    return "proposal" if raw == "proposal" else "ask"


def normalize(item: dict) -> dict:
    out = dict(item)
    out["kind"] = kind_of(item)
    if out["kind"] == "proposal" and not isinstance(out.get("choices"), list):
        out["choices"] = [dict(c) for c in DEFAULT_PROPOSAL_CHOICES]
    elif out["kind"] == "notice":
        out.pop("choices", None)
    return out


def surface_due(item: dict, now: float | None = None) -> bool:
    last = _epoch(item.get("talk_surfaced_at"))
    if last is None:
        return True
    return (now if now is not None else time.time()) - last >= SURFACE_COOLDOWN_S


def append_proposal_decision(record: dict, path: Path | None = None) -> None:
    target = path or proposal_log_path()
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(target, "a", encoding="utf-8") as out:
        out.write(json.dumps(record, ensure_ascii=False) + "\n")


def read_proposal_decisions(path: Path | None = None) -> list[dict]:
    target = path or proposal_log_path()
    try:
        lines = target.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict):
            out.append(rec)
    return out


def recently_dismissed(dedup_key: str, now: float | None = None) -> bool:
    if not dedup_key:
        return False
    current = now if now is not None else time.time()
    for rec in read_proposal_decisions():
        if rec.get("decision") != "dismiss" or rec.get("dedup_key") != dedup_key:
            continue
        ts = _epoch(rec.get("decided_at"))
        if ts is not None and current - ts < DISMISS_DEDUP_S:
            return True
    return False


def _norm_artifact(val) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    if s.startswith(("http://", "https://")):
        return s.rstrip("/")
    return os.path.normpath(os.path.expanduser(s))


def _submit_card(entry: dict, kind: str, path: Path | None = None) -> str | None:
    """Queue a proposal or notice card; deduplicate open items by source_task_id, dedup_key, or artifact."""
    target = path or asks_path()
    card = normalize(dict(entry, kind=kind))
    card.setdefault("id", f"ask-{uuid.uuid4().hex[:8]}")
    card.setdefault("asked_at", now_iso())
    for key in ("talk_surfaced_at", "talk_opened_at", "thread_id"):
        card.setdefault(key, None)
    card.setdefault("talk_surface_count", 0)
    if kind == "proposal" and recently_dismissed(str(card.get("dedup_key") or "")):
        return None

    def update():
        items = read_raw_asks(target)
        src = card.get("source_task_id")
        dkey = str(card.get("dedup_key") or "").strip()
        art = _norm_artifact(card.get("artifact"))
        for idx, r in enumerate(items):
            r_kind = kind_of(r)
            if src and r.get("source_task_id") == src and (r_kind == kind or (kind == "proposal" and r_kind == "ask")):
                return None
            if r_kind != kind:
                continue
            r_dkey = str(r.get("dedup_key") or "").strip()
            r_art = _norm_artifact(r.get("artifact"))
            if (dkey and r_dkey == dkey) or (art and r_art == art):
                updated = dict(r)
                for k, v in card.items():
                    if k in ("id", "asked_at"):
                        continue
                    if v is not None and v != "":
                        updated[k] = v
                items[idx] = updated
                save_asks(items, target)
                return updated["id"]
        items.append(card)
        save_asks(items, target)
        return card["id"]

    return with_asks_lock(target, update)


def dismiss_matching_proposals(
    *,
    source_task_id: str | None = None,
    dedup_key: str | None = None,
    artifact: str | None = None,
    path: Path | None = None,
) -> int:
    """Drop open proposal cards matching source_task_id, dedup_key, or normalized artifact."""
    src = str(source_task_id or "").strip()
    dkey = str(dedup_key or "").strip()
    art = _norm_artifact(artifact)
    if not (src or dkey or art):
        return 0
    target = path or asks_path()

    def update():
        items = read_raw_asks(target)
        kept, dropped = [], []
        for r in items:
            if kind_of(r) == "proposal" and (
                (src and r.get("source_task_id") == src)
                or (dkey and str(r.get("dedup_key") or "").strip() == dkey)
                or (art and _norm_artifact(r.get("artifact")) == art)
            ):
                dropped.append(r)
            else:
                kept.append(r)
        if dropped:
            save_asks(kept, target)
        return len(dropped)

    return with_asks_lock(target, update)


def submit_proposal(entry: dict, path: Path | None = None) -> str | None:
    """Queue a proposal card; None when deduplicated by open source_task_id or a recent dismiss."""
    return _submit_card(entry, "proposal", path)


SEEN_NOTICES_LIMIT = 10


def seen_notices_path(asks_file: Path | None = None) -> Path:
    base = asks_file or asks_path()
    return base.with_name("seen-notices.json")


def read_seen_notices(path: Path | None = None, limit: int = SEEN_NOTICES_LIMIT) -> list[dict]:
    target = path or seen_notices_path()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [r for r in data if isinstance(r, dict)][-limit:]
    except (FileNotFoundError, ValueError, OSError):
        pass
    return []


def _record_seen_notices_unlocked(entries: list[dict], path: Path | None = None) -> None:
    if not entries:
        return
    target = path or seen_notices_path()
    existing = read_seen_notices(target, limit=SEEN_NOTICES_LIMIT)
    seen_ids = {r.get("id") for r in existing if r.get("id")}
    stamp = now_iso()
    for item in entries:
        rid = item.get("id")
        if rid and rid in seen_ids:
            continue
        rec = dict(item)
        rec.setdefault("seen_at", stamp)
        existing.append(rec)
        if rid:
            seen_ids.add(rid)
    trimmed = existing[-SEEN_NOTICES_LIMIT:]
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(trimmed, ensure_ascii=False, indent=2), encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, target)


def submit_notice(entry: dict, path: Path | None = None) -> str | None:
    """Queue an informational notice (no answer required); stays in Remind until marked seen."""
    return _submit_card(entry, "notice", path)


def clear_kind(kind: str, *, decision: str, path: Path | None = None) -> int:
    """Remove all open items of a given kind ('proposal' or 'notice') and log each decision."""
    if kind not in ("proposal", "notice"):
        raise ValueError("clear_kind only supports proposal or notice")
    target = path or asks_path()
    decided_at = now_iso()

    def update():
        items = read_raw_asks(target)
        kept, cleared = [], []
        for r in items:
            if kind_of(r) == kind:
                cleared.append(r)
            else:
                kept.append(r)
        for r in cleared:
            append_proposal_decision({
                "id": r.get("id") or "",
                "decision": decision,
                "kind": kind,
                "dedup_key": r.get("dedup_key") or "",
                "source_task_id": r.get("source_task_id") or "",
                "room": r.get("room") or "",
                "decided_at": decided_at,
            }, target.with_name("proposal-decisions.jsonl"))
        if cleared:
            save_asks(kept, target)
            if kind == "notice":
                _record_seen_notices_unlocked(cleared, seen_notices_path(target))
        return len(cleared)

    return with_asks_lock(target, update)


def update_ask(ask_id: str, fn, path: Path | None = None) -> dict | None:
    target = path or asks_path()

    def update():
        items = read_raw_asks(target)
        hit = None
        for r in items:
            if r.get("id") == ask_id:
                fn(r)
                hit = r
        if hit is not None:
            save_asks(items, target)
        return hit

    return with_asks_lock(target, update)


def drop_ask(ask_id: str, path: Path | None = None) -> dict | None:
    target = path or asks_path()

    def update():
        items = read_raw_asks(target)
        hit = next((r for r in items if r.get("id") == ask_id), None)
        if hit is not None:
            save_asks([r for r in items if r.get("id") != ask_id], target)
            if kind_of(hit) == "notice":
                _record_seen_notices_unlocked([hit], seen_notices_path(target))
        return hit

    return with_asks_lock(target, update)
