"""Read-only TaskBoard Artifacts listing strictly safe http/https URLs from local board data."""
from __future__ import annotations

import datetime as dt
import re
from typing import Any
from urllib.parse import urlparse

_URL_RE = re.compile(r"https?://[^\s<>\"')\]}]+", re.I)
_ALLOWED_DAYS = (14, 30)
_IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg")
_VIDEO_EXTS = (".mp4", ".webm", ".mov")
_DOC_HOSTS = ("docs.google.com", "drive.google.com", "notion.so", "www.notion.so")


def _safe_http_url(raw: str) -> str:
    cleaned = str(raw or "").strip().rstrip(".,;:")
    if not cleaned:
        return ""
    try:
        parsed = urlparse(cleaned)
    except ValueError:
        return ""
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    return cleaned


def _classify_url(url: str) -> str:
    try:
        parsed = urlparse(url)
    except ValueError:
        return "url"
    host = (parsed.hostname or "").lower()
    path = (parsed.path or "").lower()
    if host == "github.com" and ("/pull/" in path or "/issues/" in path or "/releases/" in path):
        return "pr"
    if any(path.endswith(ext) for ext in _VIDEO_EXTS) or host in ("youtube.com", "www.youtube.com", "youtu.be"):
        return "video"
    if any(path.endswith(ext) for ext in _IMAGE_EXTS):
        return "image"
    if host in _DOC_HOSTS or path.endswith(".pdf") or path.endswith(".md"):
        return "doc"
    return "url"


def _parse_iso_dt(raw: Any) -> dt.datetime | None:
    text = str(raw or "").strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed


def _extract_urls(text: Any) -> list[str]:
    if not text:
        return []
    out: list[str] = []
    for match in _URL_RE.findall(str(text)):
        safe = _safe_http_url(match)
        if safe:
            out.append(safe)
    return out


def collect_artifacts(
    projects: list[dict[str, Any]],
    tasks: list[dict[str, Any]],
    *,
    days: int = 14,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    if days not in _ALLOWED_DAYS:
        raise ValueError("days must be 14 or 30")
    ref_now = now or dt.datetime.now(dt.timezone.utc)
    cutoff = ref_now - dt.timedelta(days=days)
    proj_names = {str(p["id"]): str(p.get("name") or p["id"]) for p in projects if isinstance(p, dict) and p.get("id")}

    seen: dict[tuple[str, str], dict[str, Any]] = {}
    counts: dict[str, int] = {"pr": 0, "doc": 0, "video": 0, "image": 0, "url": 0}

    for task in tasks:
        if not isinstance(task, dict):
            continue
        tid = str(task.get("id") or "")
        ts = _parse_iso_dt(task.get("updated_at") or task.get("created_at"))
        if ts is not None and ts < cutoff:
            continue
        ts_iso = ts.isoformat() if ts is not None else str(task.get("updated_at") or "")
        pid = str(task.get("project_id") or "")
        title = str(task.get("title") or tid)

        candidates: list[tuple[str, str]] = []
        primary = _safe_http_url(str(task.get("link_url") or ""))
        if primary:
            candidates.append((primary, "link"))
        for u in _extract_urls(task.get("body")):
            candidates.append((u, "body"))
        for note in task.get("notes") or []:
            if isinstance(note, dict):
                for u in _extract_urls(note.get("body")):
                    candidates.append((u, "note"))
        for url, source in candidates:
            key = (tid, url)
            if key in seen:
                continue
            kind = _classify_url(url)
            seen[key] = {
                "id": f"{tid}:{len(seen)}",
                "task_id": tid,
                "task_title": title,
                "project_id": pid,
                "project_name": proj_names.get(pid, "No project" if not pid else pid),
                "url": url,
                "kind": kind,
                "source": source,
                "updated_at": ts_iso,
            }

    items = sorted(seen.values(), key=lambda r: (r["updated_at"], r["task_title"].lower()), reverse=True)
    for item in items:
        counts[item["kind"]] = counts.get(item["kind"], 0) + 1

    return {
        "days": days,
        "count": len(items),
        "counts": counts,
        "items": items[:200],
        "truncated": len(items) > 200,
        "local_files": {
            "available": False,
            "reason": "Local file browsing is disabled in standalone public RoomDeck; attach http/https URLs to tasks.",
        },
    }
