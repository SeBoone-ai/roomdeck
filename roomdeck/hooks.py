"""Hook configuration and per-room hook state for log/hook-driven room status."""

import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path

ROOM_RE = re.compile(r"^[A-Za-z0-9._-]+$")
SUMMARY_KEYS = ("command", "cmd", "file_path", "path", "pattern", "query", "url", "description")


def state_dir():
    return Path(os.environ.get("ROOMDECK_STATE") or Path.home() / ".local/state/roomdeck")


def hooks_dir():
    raw = os.environ.get("ROOMDECK_HOOK_DIR")
    return Path(raw) if raw else state_dir() / "hooks"


def hook_file(session):
    if not isinstance(session, str) or not ROOM_RE.fullmatch(session):
        raise ValueError(f"invalid room name: {session!r}")
    return hooks_dir() / f"{session}.json"


def session_file(session):
    if not isinstance(session, str) or not ROOM_RE.fullmatch(session):
        raise ValueError(f"invalid room name: {session!r}")
    return hooks_dir() / f"{session}.session.json"


def hook_script_path():
    return Path(__file__).resolve().parents[1] / "bin" / "deck-hook"


def _atomic_write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp_name, path)
    except BaseException:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def claude_settings_path(role=None):
    """Ensure a Claude --settings JSON with hook definitions only (never statusLine)."""
    is_work = role not in ("main", "conductor")
    name = "claude-settings-work.json" if is_work else "claude-settings-base.json"
    path = hooks_dir() / name
    cmd = str(hook_script_path())
    data = {
        "hooks": {
            "SessionStart": [{"hooks": [{"type": "command", "command": f"{cmd} claude SessionStart"}]}],
            "PermissionRequest": [{"matcher": "*", "hooks": [{"type": "command", "command": f"{cmd} claude PermissionRequest"}]}],
            "PostToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": f"{cmd} claude PostToolUse"}]}],
            "UserPromptSubmit": [{"hooks": [{"type": "command", "command": f"{cmd} claude UserPromptSubmit"}]}],
            "Stop": [{"hooks": [{"type": "command", "command": f"{cmd} claude Stop"}]}],
        }
    }
    if is_work:
        data["outputStyle"] = "Default"
    rendered = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    try:
        existing = path.read_text(encoding="utf-8") if path.is_file() else ""
    except OSError:
        existing = ""
    if existing != rendered:
        _atomic_write(path, rendered)
    return path


def codex_hook_args():
    """Return -c MatcherGroup hook flags and trust bypass for Codex without touching user notify settings."""
    cmd = str(hook_script_path())
    events = ("SessionStart", "PermissionRequest", "PostToolUse", "Stop")
    args = ["--dangerously-bypass-hook-trust"]
    state_entries = []
    for ev in events:
        body = f"{cmd} codex {ev}"
        args.extend(["-c", f'hooks.{ev}=[{{hooks=[{{type="command",command={json.dumps(body)}}}]}}]'])
        digest = "sha256:" + hashlib.sha256(body.encode("utf-8")).hexdigest()
        state_entries.append(f'"/config.toml:{ev}:0:0"={{trusted_hash="{digest}"}}')
    args.extend(["-c", "hooks.state={" + ",".join(state_entries) + "}"])
    return args


def _extract_summary(payload):
    if not isinstance(payload, dict):
        return "", ""
    tool = str(payload.get("tool_name") or payload.get("tool") or payload.get("toolName") or "")[:80]
    tool_input = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else payload
    summary = ""
    for key in SUMMARY_KEYS:
        val = tool_input.get(key)
        if isinstance(val, str) and val.strip():
            summary = val.strip().splitlines()[0][:140]
            break
    if not summary and isinstance(payload.get("message"), str):
        summary = payload["message"].strip().splitlines()[0][:140]
    return tool, summary


def record_event(session, cli, event, payload=None):
    """Persist the latest hook event for a room."""
    now = time.time()
    if event == "SessionStart":
        p = payload if isinstance(payload, dict) else {}
        session_id = str(p.get("session_id") or p.get("sessionId") or "").strip()
        transcript_path = str(p.get("transcript_path") or p.get("transcriptPath") or "").strip()
        data = {
            "cli": cli,
            "session_id": session_id,
            "transcript_path": transcript_path,
            "ts": now,
        }
        _atomic_write(session_file(session), json.dumps(data, ensure_ascii=False))
        return data
    path = hook_file(session)
    if event == "PermissionRequest":
        tool, summary = _extract_summary(payload)
        data = {
            "status": "approval",
            "cli": cli,
            "event": event,
            "tool": tool,
            "summary": summary,
            "ts": now,
        }
    elif event in ("PostToolUse", "UserPromptSubmit", "PreToolUse"):
        data = {"status": "working", "cli": cli, "event": event, "ts": now}
    elif event == "Stop":
        data = {"status": "input", "cli": cli, "event": event, "ts": now}
    else:
        return None
    _atomic_write(path, json.dumps(data, ensure_ascii=False))
    return data


def read_hook(session):
    try:
        path = hook_file(session)
    except ValueError:
        return None
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def read_session(session):
    try:
        path = session_file(session)
    except ValueError:
        return None
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def clear_hook(session):
    try:
        path = hook_file(session)
        if path.is_file():
            path.unlink()
    except (OSError, ValueError):
        pass


def clear_session(session):
    try:
        path = session_file(session)
        if path.is_file():
            path.unlink()
    except (OSError, ValueError):
        pass


def mark_responded(session):
    """Clear an active approval state immediately after the user responds."""
    cur = read_hook(session)
    if cur and cur.get("status") == "approval":
        _atomic_write(hook_file(session), json.dumps({
            "status": "working",
            "cli": cur.get("cli", ""),
            "event": "responded",
            "ts": time.time(),
        }, ensure_ascii=False))


def effective_approval(session, log_mtime=None, open_turn=None):
    """Return active approval payload if not superseded by newer log activity or turn end."""
    data = read_hook(session)
    if not data or data.get("status") != "approval":
        return None
    from .chatlog import QUESTION_TOOLS
    if data.get("tool") in QUESTION_TOOLS:
        return None
    hook_ts = float(data.get("ts") or 0)
    # PreToolUse ask hooks fire right before Claude flushes the tool_use entry to the transcript.
    grace = 2.0 if data.get("event") == "PreToolUse" else 0.05
    # If Escape closed the dialog without firing a hook, newer log writes or turn end clear it.
    if open_turn is False or (log_mtime is not None and log_mtime > hook_ts + grace):
        _atomic_write(hook_file(session), json.dumps({
            "status": "input" if open_turn is False else "working",
            "cli": data.get("cli", ""),
            "event": "log_superseded",
            "ts": time.time(),
        }, ensure_ascii=False))
        return None
    return {
        "kind": "permission_approval",
        "id": f"hook:{int(hook_ts * 1000)}",
        "cli": data.get("cli", ""),
        "tool": data.get("tool", ""),
        "summary": data.get("summary", ""),
        "ts": hook_ts,
    }
