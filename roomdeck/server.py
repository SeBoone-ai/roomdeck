#!/usr/bin/env python3
"""RoomDeck server: serves the deck UI and bridges it to tmux rooms via capture-pane / send-keys."""

import hashlib
import ipaddress
import platform
import itertools
import json
import os
import re
import select
import shutil
import socket
import subprocess
import threading
import time
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import ask_store, chat, conductor_step, foundry, hooks, project_rooms, room, sysinfo, topics
from .board import api as board_api, is_enabled as board_enabled, reader as board_reader

HOST = os.environ.get("ROOMDECK_HOST", "127.0.0.1")
PORT = int(os.environ.get("ROOMDECK_PORT", "7690"))
STATIC = Path(__file__).resolve().parent / "static"
STATIC_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".png": "image/png",
}
DEFAULT_SITE = {
    "hosts": ["localhost", "127.0.0.1"],
    "origins": [f"http://localhost:{PORT}", f"http://127.0.0.1:{PORT}"],
    "devices": [],
}
DEFAULT_COMMANDS = [
    {"id": "compact", "label": "Compact", "text": "/compact"},
    {"id": "clear", "label": "Clear", "text": "/clear"},
]
SITE_ORIGIN_RE = re.compile(r"https?://[A-Za-z0-9.-]+(:\d+)?")
WHEEL = {"WheelUp": 64, "WheelDown": 65}
KEYS = {
    *WHEEL,
    "Enter",
    "Escape",
    "Tab",
    "BTab",
    "BSpace",
    "DC",
    "Up",
    "Down",
    "Left",
    "Right",
    "Home",
    "End",
    "PageUp",
    "PageDown",
    "M-Enter",
    "S-Left",
    "y",
    "a",
    *(str(n) for n in range(1, 10)),
    *(f"F{n}" for n in range(1, 13)),
    *(f"C-{c}" for c in "abcdefghijklmnopqrstuvwxyz"),
}
STREAM_MAX = 16
DROP_MAX = 50 * 1024 * 1024
IMAGE_MAX = 20 * 1024 * 1024
IMAGE_TYPES = ((b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpg"), (b"GIF87a", "gif"), (b"GIF89a", "gif"))
DROP_KEEP_SECONDS = 7 * 86400
ALLOWED_DROP_EXTENSIONS = frozenset({
    ".md", ".markdown", ".txt", ".text", ".rst", ".adoc", ".org",
    ".pdf", ".rtf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".odt", ".ods", ".odp", ".pages", ".numbers", ".key",
    ".json", ".jsonl", ".ndjson", ".csv", ".tsv", ".yaml", ".yml",
    ".toml", ".ini", ".cfg", ".conf", ".xml", ".svg", ".ics", ".sql",
    ".html", ".htm", ".css", ".scss", ".less",
    ".py", ".pyi", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx",
    ".sh", ".bash", ".zsh", ".fish", ".rb", ".go", ".rs", ".java",
    ".c", ".cpp", ".cc", ".h", ".hpp", ".cs", ".php", ".swift", ".kt",
    ".r", ".lua", ".pl", ".ipynb", ".log", ".diff", ".patch",
    ".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z",
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico", ".avif",
    ".mp3", ".wav", ".ogg", ".m4a", ".flac", ".mp4", ".webm", ".mov",
})
FRAME_SECONDS = 0.15
CHAT_POLL_SECONDS = 0.2
CHAT_BIND_SECONDS = 1.0
PING_SECONDS = 15
HISTORY_MAX = 2000
TEXT_MAX = 100_000
ASK_ID_RE = re.compile(r"^ask-[0-9a-f]{4,32}$")
FACTS = "|".join(
    [
        "#{cursor_x}",
        "#{cursor_y}",
        "#{pane_width}",
        "#{pane_height}",
        "#{pane_current_path}",
        "#{alternate_on}",
        "#{cursor_flag}",
        "#{mouse_any_flag}",
        "#{mouse_sgr_flag}",
        "#{history_size}",
    ]
)

wakeups = {}
wakeups_lock = threading.Lock()
viewers = {}
views_lock = threading.Lock()
VIEW_MARK = "@roomdeck_view"
owners = {}
WIN_RE = re.compile(r"[A-Za-z0-9-]{1,64}")


class StreamTicket:
    def __init__(self, win, event):
        self.win, self.event, self.lost = win, event, set()


def take_rooms(ticket, sessions, claims):
    mine, moved = [], []
    with wakeups_lock:
        for session in sessions:
            owner = owners.get(session)
            if owner and owner["win"] != ticket.win and session not in claims:
                moved.append(session)
                continue
            if owner and owner["win"] != ticket.win:
                for other in owner["streams"]:
                    other.lost.add(session)
                    other.event.set()
                owner = None
            if owner is None:
                owner = owners[session] = {"win": ticket.win, "streams": set()}
            owner["streams"].add(ticket)
            mine.append(session)
    return mine, moved


def drop_rooms(ticket, sessions):
    with wakeups_lock:
        for session in sessions:
            owner = owners.get(session)
            if owner and ticket in owner["streams"]:
                owner["streams"].discard(ticket)
                if not owner["streams"]:
                    del owners[session]


def wake(session):
    with wakeups_lock:
        for event in wakeups.get(session, ()):
            event.set()


def subscribe(event, sessions):
    with wakeups_lock:
        for session in sessions:
            wakeups.setdefault(session, set()).add(event)


def unsubscribe(event, sessions):
    with wakeups_lock:
        for session in sessions:
            wakeups.get(session, set()).discard(event)


def session_id(session):
    return room.tmux("display-message", "-p", "-t", f"={session}:", "#{session_id}").stdout.strip()


def original_view(session):
    mark = room.tmux("show-options", "-w", "-v", "-t", f"={session}:", VIEW_MARK).stdout.split()
    if len(mark) == 3 and mark[0].isdigit() and mark[1].isdigit():
        return {"size": mark[:2], "manual": mark[2] == "1"}
    if mark:
        return {"size": [], "manual": False}
    size = room.tmux("display-message", "-p", "-t", f"={session}:", "#{window_width} #{window_height}").stdout.split()
    manual = room.tmux("show-options", "-w", "-t", f"={session}:", "window-size").stdout.strip()
    return {"size": size, "manual": bool(manual)}


def watch_start(session):
    with views_lock:
        if session in viewers:
            viewers[session]["count"] += 1
            return
        viewers[session] = dict(original_view(session), count=1, sid=session_id(session))


def watch_end(session):
    with views_lock:
        view = viewers.get(session)
        if not view:
            return
        view["count"] -= 1
        if view["count"]:
            return
        del viewers[session]
        if session_id(session) != view["sid"]:
            return
        if len(view["size"]) == 2 and all(v.isdigit() for v in view["size"]):
            room.tmux("resize-window", "-t", f"={session}:", "-x", view["size"][0], "-y", view["size"][1])
        if not view["manual"]:
            room.tmux("set-option", "-w", "-u", "-t", f"={session}:", "window-size")
        room.tmux("set-option", "-w", "-u", "-t", f"={session}:", VIEW_MARK)


def split_lines(text):
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines


REF_RE = re.compile(r"^[0-9a-f]{12}$")


def action_key(action_id):
    text = str(action_id or "").strip()
    if not text:
        return ""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def room_matches_ref(session, want_ref):
    if not want_ref:
        return True
    if not REF_RE.fullmatch(want_ref):
        return False
    try:
        for row in room.sessions():
            if row.get("name") == session:
                actual = row.get("ref") or room.room_ref(row.get("id") or "")
                return bool(actual) and actual == want_ref
    except (room.RoomError, OSError, subprocess.TimeoutExpired):
        return False
    return False


def parse_stream_refs(raw_refs, single_ref, rooms):
    out = {}
    if raw_refs:
        for pair in raw_refs.split(","):
            if ":" not in pair:
                continue
            name, ref = pair.split(":", 1)
            name = name.strip()
            ref = ref.strip()
            if name and ref:
                out[name] = ref
    elif single_ref and len(rooms) == 1:
        out[rooms[0]] = single_ref.strip()
    return out


def snapshot(session):
    result = room.tmux(
        "display-message", "-p", "-t", f"={session}:", FACTS,
        ";",
        "capture-pane", "-p", "-e", "-N", "-t", f"={session}:",
    )
    if result.returncode:
        error = result.stderr.strip()
        raise RuntimeError(error.splitlines()[0] if error else "capture failed")
    first, _, rest = result.stdout.partition("\n")
    x, y, cols, rows, cwd, alt, cursor, mouse, sgr, hist_size = (first.rstrip("\n").split("|") + [""] * 10)[:10]
    lines = split_lines(rest)
    return {
        "cursor": [int(x or 0), int(y or 0)],
        "cols": int(cols or 0),
        "rows": int(rows or 0),
        "cwd": cwd,
        "alt": alt == "1",
        "wheel": mouse == "1" and sgr == "1",
        "showCursor": cursor != "0",
        "histSize": int(hist_size or 0),
        "lines": lines,
    }


def history_with_size(session, count):
    count = max(1, min(int(count), HISTORY_MAX))
    result = room.tmux(
        "display-message", "-p", "-t", f"={session}:", "#{history_size}",
        ";",
        "capture-pane", "-p", "-e", "-N", "-S", f"-{count}", "-E", "-1", "-t", f"={session}:",
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "capture failed")
    first, _, rest = result.stdout.partition("\n")
    avail = int(first.strip() or "0")
    if avail <= 0:
        return [], 0
    return split_lines(rest)[-avail:], avail


def history(session, count):
    lines, _ = history_with_size(session, count)
    return lines


def pane_target(session):
    return session.pane if isinstance(session, room.InputTarget) else f"={session}:"


def input_command(session, *args):
    return session.run(*args) if isinstance(session, room.InputTarget) else room.tmux(*args)


def send_keys(session, keys):
    if not isinstance(keys, list) or not keys or not all(k in KEYS for k in keys):
        raise ValueError("key not allowed")
    for wheel, group in itertools.groupby(keys, key=lambda k: k in WHEEL):
        group = list(group)
        if wheel:
            send_wheel(session, group)
            continue
        result = input_command(session, "send-keys", "-t", pane_target(session), *group)
        if result.returncode:
            raise RuntimeError(result.stderr.strip())


def send_wheel(session, steps):
    # Only an app requesting SGR mouse reports reads these as wheel steps; elsewhere they arrive as typed text.
    info = room.tmux(
        "display-message",
        "-p",
        "-t",
        pane_target(session),
        "#{mouse_any_flag} #{mouse_sgr_flag} #{pane_width} #{pane_height}",
    ).stdout.split()
    if len(info) != 4 or info[:2] != ["1", "1"]:
        return
    x, y = max(1, int(info[2]) // 2), max(1, int(info[3]) // 3)
    result = input_command(session, "send-keys", "-t", pane_target(session), "-l", "--", "".join(f"\x1b[<{WHEEL[k]};{x};{y}M" for k in steps))
    if result.returncode:
        raise RuntimeError(result.stderr.strip())


def send_text(session, text, *, paste=False):
    if not isinstance(text, str) or not text or len(text) > TEXT_MAX:
        raise ValueError("bad text")
    buffer = "input-" + uuid.uuid4().hex
    result = room.tmux("load-buffer", "-b", buffer, "-", input_text=text.replace("\r\n", "\n"))
    if result.returncode == 0:
        try:
            bracket = ["-p"] if paste or "\n" in text or "\r" in text else []
            result = input_command(session, "paste-buffer", *bracket, "-d", "-b", buffer, "-t", pane_target(session))
        finally:
            room.tmux("delete-buffer", "-b", buffer)
    if result.returncode:
        raise RuntimeError(result.stderr.strip())


def resize(session, cols, rows):
    cols, rows = int(cols), int(rows)
    if not (20 <= cols <= 500 and 5 <= rows <= 200):
        raise ValueError("bad size")
    with views_lock:
        view = viewers.get(session) or original_view(session)
        if len(view["size"]) == 2:
            room.tmux("set-option", "-w", "-t", f"={session}:", VIEW_MARK, f"{view['size'][0]} {view['size'][1]} {int(view['manual'])}")
    cur_size = room.tmux("display-message", "-p", "-t", f"={session}:", "#{window_width} #{window_height}")
    if cur_size.returncode == 0 and cur_size.stdout.strip().split() == [str(cols), str(rows)]:
        return
    result = room.tmux("resize-window", "-t", f"={session}:", "-x", str(cols), "-y", str(rows))
    if result.returncode:
        raise RuntimeError(result.stderr.strip())


def redraw(session, cols, rows):
    cols, rows = int(cols), int(rows)
    if not (20 <= cols <= 500 and 5 <= rows <= 200):
        raise ValueError("bad size")
    bump = cols - 1 if cols > 20 else cols + 1
    resize(session, bump, rows)
    time.sleep(0.05)
    resize(session, cols, rows)


def config():
    return room.config()


def load_site():
    given = config().get("site")
    site = dict(DEFAULT_SITE, **(given if isinstance(given, dict) else {}))
    texts = lambda key: [v for v in site.get(key) or [] if isinstance(v, str)]
    origins = [o for o in texts("origins") if SITE_ORIGIN_RE.fullmatch(o)]
    devices = None
    if site.get("devices") is not None:
        try:
            devices = {ipaddress.ip_address(value.strip()) for value in texts("devices")}
        except ValueError:
            devices = set()
    return set(texts("hosts")), set(origins), devices


def load_commands():
    raw = config().get("commands")
    if not isinstance(raw, list):
        return list(DEFAULT_COMMANDS)
    out = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        cid = str(item.get("id") or "").strip()
        label = str(item.get("label") or cid).strip()
        text = item.get("text")
        if cid and label and isinstance(text, str) and text:
            out.append({"id": cid[:32], "label": label[:32], "text": text[:1000]})
    return out


SERVER_START = str(time.time_ns())
BUILD_ID_OVERRIDE = None


def build_id():
    if BUILD_ID_OVERRIDE is not None:
        return str(BUILD_ID_OVERRIDE)
    env_id = os.environ.get("ROOMDECK_BUILD_ID")
    if env_id:
        return env_id
    h = hashlib.sha256(SERVER_START.encode())
    for p in sorted(STATIC.glob("*")):
        if p.is_file():
            try:
                st = p.stat()
                h.update(f"{p.name}:{st.st_size}:{st.st_mtime_ns};".encode())
            except OSError:
                pass
    return h.hexdigest()[:12]


ALLOWED_HOSTS, ALLOWED_ORIGINS, DEVICES = load_site()


_FOUNDRY_CACHE_SECONDS = 2.0
_foundry_cache = {"at": 0.0, "payload": None}
_foundry_cache_lock = threading.Lock()


def _foundry_payload():
    now_mono = time.monotonic()
    with _foundry_cache_lock:
        if _foundry_cache["payload"] is not None and (now_mono - _foundry_cache["at"]) < _FOUNDRY_CACHE_SECONDS:
            return _foundry_cache["payload"]
        rows = room_rows()
        asks = load_asks()
        board_data = board_reader.read_board()
        try:
            jobs = topics.read_json(topics.folder() / "traffic", {})
        except (OSError, ValueError):
            jobs = {}
        pj_data = project_rooms.list_rooms() if project_rooms.is_enabled() else []
        payload = foundry.build_payload(rows, asks, board_data, jobs, project_rooms_data=pj_data)
        _foundry_cache["at"] = time.monotonic()
        _foundry_cache["payload"] = payload
        return payload


def _clear_foundry_cache():
    with _foundry_cache_lock:
        _foundry_cache["at"] = 0.0
        _foundry_cache["payload"] = None


def room_rows():
    buffers = set(room.tmux("list-buffers", "-F", "#{buffer_name}").stdout.splitlines())
    rows = []
    for row in room.sessions():
        kind = room.kind_of(row["name"])
        try:
            state = room.classify(row["name"])
        except room.RoomError:
            state = "unknown"
        if row["name"] == room.WATCH and state == "input":
            state = "standby"
        status = chat.room_status(row["name"])
        action = effective_action(row["name"], status)
        rows.append(dict(
            row,
            ref=room.room_ref(row.get("id") or ""),
            draft=("draft-" + row["id"]) in buffers,
            client=kind,
            cli=status.get("cli") or kind,
            state=state,
            stateLabel=room.STATES[state],
            pendingAction=action,
            model=status.get("model") or "",
            effort=status.get("effort") or "",
            permissionMode=status.get("permission_mode") or "",
            pickerSeq=status.get("picker_seq") or 0,
            contextUsage=status.get("context_usage"),
        ))
    return rows


_ROOM_SUBMIT_LOCKS = {}
_ROOM_SUBMIT_LOCKS_GUARD = threading.Lock()
_RESPONDED_ACTIONS = {}
_LAST_ACTION_RESPONDED_AT = {}
_RESPONDED_LOCK = threading.Lock()


def _room_submit_lock(session):
    with _ROOM_SUBMIT_LOCKS_GUARD:
        lock = _ROOM_SUBMIT_LOCKS.get(session)
        if lock is None:
            lock = threading.Lock()
            _ROOM_SUBMIT_LOCKS[session] = lock
        return lock


def _mark_responded_action(session, action_id):
    with _RESPONDED_LOCK:
        _LAST_ACTION_RESPONDED_AT[session] = time.monotonic()
        if action_id:
            _RESPONDED_ACTIONS[session] = action_id
            if len(_RESPONDED_ACTIONS) > 64:
                _RESPONDED_ACTIONS.pop(next(iter(_RESPONDED_ACTIONS)))


class SubmitRefused(Exception):
    def __init__(self, message, *, state="unknown", uncertain=False):
        super().__init__(message)
        self.state = state
        self.uncertain = uncertain


class AskNotFoundError(Exception):
    pass


def effective_action(session, status=None):
    if status is None:
        status = chat.room_status(session)
    open_turn = status.get("open_turn") if status.get("bound", True) else None
    approval = hooks.effective_approval(session, status.get("log_mtime"), open_turn)
    if approval:
        return approval
    pending = status.get("pending_action")
    if isinstance(pending, dict) and pending.get("id"):
        with _RESPONDED_LOCK:
            if _RESPONDED_ACTIONS.get(session) == pending.get("id"):
                return None
    if pending is None and open_turn is True:
        tui_approval = room.detect_tui_approval(session, cli=status.get("cli") or "", open_turn=True)
        if isinstance(tui_approval, dict):
            with _RESPONDED_LOCK:
                if _RESPONDED_ACTIONS.get(session) == tui_approval.get("id"):
                    return None
            return tui_approval
    return pending


def read_gate(session, *, pre_enter=False, allow_ask=False):
    """Verify room is not in ask/approval/ended state before sending or pressing Enter."""
    try:
        status = chat.room_status(session)
    except (TypeError, ValueError, room.RoomError):
        status = {}
    try:
        state = room.classify_from(session, status=status, check=False)
    except (TypeError, ValueError, room.RoomError):
        state = "unknown"
    action = effective_action(session, status)
    if state == "ended":
        raise SubmitRefused(f"{session} has ended", state="ended", uncertain=pre_enter)
    if state == "approval" or (isinstance(action, dict) and action.get("kind") != "question"):
        raise SubmitRefused(f"{session} is awaiting approval", state="approval", uncertain=pre_enter)
    if isinstance(action, dict) and action.get("kind") == "question":
        if allow_ask:
            return "ask"
        raise SubmitRefused(f"{session} is awaiting answer", state="ask", uncertain=pre_enter)
    return state


def _capture_agy_bang_output(session, cmd, call_id, at_iso, *, conv=None, timeout_s=12.0):
    """Poll agy tmux pane briefly for local !cmd output and persist a synthetic chat result."""
    deadline = time.monotonic() + timeout_s
    out_text = ""
    truncated = False
    done = False
    while time.monotonic() < deadline:
        time.sleep(0.15)
        try:
            res = room.tmux("capture-pane", "-t", f"={session}:", "-p", "-S", "-120")
        except Exception:
            break
        if res.returncode != 0:
            break
        done, extracted, trunc = chat.extract_agy_bang_result(res.stdout, cmd)
        if extracted:
            out_text = extracted
            truncated = trunc
        if done:
            break
    status = "ok"
    if not done:
        if out_text:
            out_text = f"{out_text}\n…(timeout)"
            truncated = True
        else:
            status = "error"
            out_text = "(output capture timed out)"
    chat.push_synthetic_event(session, {
        "at": at_iso,
        "kind": "result",
        "id": call_id,
        "name": "!",
        "status": status,
        "text": out_text,
        "truncated": truncated,
        "exit": None,
    }, conv=conv)


def submit_text(session, text, *, target=None, check_guard=True, allow_ask=False):
    """Send text and submit with per-room lock, pre-send readGate, and pre-Enter re-check."""
    dest = target if target is not None else session
    with _room_submit_lock(session):
        with _RESPONDED_LOCK:
            last_at = _LAST_ACTION_RESPONDED_AT.get(session, 0.0)
        elapsed = time.monotonic() - last_at
        if 0 <= elapsed < 0.15:
            time.sleep(0.15 - elapsed)
        if check_guard:
            read_gate(session, pre_enter=False, **({"allow_ask": True} if allow_ask else {}))
        client = room.effective_client(session)
        profile = room.input_profile(client)
        is_bang = isinstance(text, str) and text.startswith("!")
        if is_bang:
            send_text(dest, "!", paste=False)
            if len(text) > 1:
                time.sleep(0.08)
                send_text(dest, text[1:], paste=room.should_paste_text(text[1:]))
        else:
            send_text(dest, text, paste=room.should_paste_text(text))
        settle = profile["paste_settle_s"] if room.should_paste_text(text) else profile["settle_s"]
        settle = max(settle, float(profile.get("enter_pause_s") or 0))
        if is_bang:
            settle = max(settle, 0.15)
        if settle > 0:
            time.sleep(settle)
        if check_guard:
            read_gate(session, pre_enter=True, **({"allow_ask": True} if allow_ask else {}))
        send_keys(dest, [profile["submit_key"]])
        if is_bang and client == "agy":
            cmd = text[1:].strip()
            at_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            call_id = f"agy-bang-{uuid.uuid4().hex[:8]}"
            info = chat.bind_info(session)
            conv = info.get("conv") if info else None
            chat.push_synthetic_event(session, {"at": at_iso, "kind": "user", "text": text}, conv=conv)
            chat.push_synthetic_event(session, {
                "at": at_iso,
                "kind": "tool",
                "id": call_id,
                "name": "!",
                "summary": cmd[:160],
                "args": {"command": cmd[:600]},
            }, conv=conv)
            threading.Thread(
                target=_capture_agy_bang_output,
                args=(session, cmd, call_id, at_iso),
                kwargs={"conv": conv},
                daemon=True,
            ).start()


def _async_question_reply(action, choice):
    mapped = {"yes": "1", "always": "2"}.get(choice, choice)
    if mapped not in ("1", "2", "3", "4", "5", "6", "7", "8", "9"):
        return None
    qs = action.get("questions") if isinstance(action.get("questions"), list) else []
    opts = qs[0].get("options") if qs and isinstance(qs[0], dict) and isinstance(qs[0].get("options"), list) else []
    idx = int(mapped) - 1
    if 0 <= idx < len(opts) and isinstance(opts[idx], dict) and opts[idx].get("label"):
        return f"{mapped}. {opts[idx]['label']}"
    return mapped


def _send_key_steps(dest, keys):
    for idx, key in enumerate(keys):
        if idx > 0:
            time.sleep(0.15)
        send_keys(dest, [key])


def _question_option_count(action):
    if not isinstance(action, dict) or action.get("kind") != "question":
        return 0
    qs = action.get("questions") if isinstance(action.get("questions"), list) else []
    opts = qs[0].get("options") if qs and isinstance(qs[0], dict) and isinstance(qs[0].get("options"), list) else []
    return len(opts)


CANCEL_QUESTION_TEXT = "(Question cancelled. Continuing chat without an answer.)"


def verify_dialog_command(action, expected_command):
    """Return True when expected_command matches the live action command/summary."""
    expected = " ".join(str(expected_command or "").split())
    if not expected:
        return True
    if not isinstance(action, dict):
        return False
    actual = " ".join(str(action.get("command") or action.get("summary") or "").split())
    if not actual:
        return False
    return actual == expected or expected in actual


def _wait_for_tui_approval(session, *, cli="codex", timeout_s=1.0, poll_s=0.08):
    """Wait briefly for a Codex approval prompt to render before sending a key."""
    deadline = time.monotonic() + timeout_s
    while True:
        live = room.detect_tui_approval(session, cli=cli, open_turn=True, fresh=True)
        if isinstance(live, dict):
            return live
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return None
        time.sleep(min(poll_s, remaining))


def respond_to_action(session, body, *, target=None):
    dest = target if target is not None else session
    choice = str(body.get("choice") or "").strip()
    action_id = str(body.get("action_id") or "").strip()
    expected_command = str(body.get("expected_command") or "").strip()
    if choice not in {"1", "2", "3", "4", "5", "6", "7", "8", "9", "yes", "always", "no", "esc", "custom"}:
        raise ValueError("invalid choice")
    custom_text = str(body.get("text") or "").strip() if choice == "custom" else ""
    if choice == "custom" and not custom_text:
        raise ValueError("text required")
    status = chat.room_status(session)
    action = effective_action(session, status)
    if action_id and (not action or action.get("id") != action_id):
        return False
    if choice in ("yes", "always") and expected_command and not verify_dialog_command(action, expected_command):
        return False
    cli = str((status.get("cli") if isinstance(status, dict) else "") or room.effective_client(session) or "").lower()
    if isinstance(action, dict) and (action.get("source") == "tui" or str(action.get("id") or "").startswith("tui:")):
        live = room.detect_tui_approval(session, cli=cli, open_turn=True, fresh=True)
        if not isinstance(live, dict) or live.get("id") != action.get("id") or (action_id and live.get("id") != action_id):
            room.invalidate_tui_approval_cache(session)
            return False
        if choice in ("yes", "always") and expected_command and not verify_dialog_command(live, expected_command):
            room.invalidate_tui_approval_cache(session)
            return False
    is_codex = cli == "codex"
    if (
        is_codex
        and choice in ("yes", "always", "no")
        and isinstance(action, dict)
        and action.get("kind") == "permission_approval"
        and action.get("source") != "tui"
    ):
        live = _wait_for_tui_approval(session, cli="codex")
        if live is None:
            room.invalidate_tui_approval_cache(session)
            return False
    is_async_codex = isinstance(action, dict) and action.get("name") == "request_user_input_async"
    is_question_cancel = choice == "esc" and (not isinstance(action, dict) or action.get("kind") == "question")
    if is_question_cancel:
        custom_text = CANCEL_QUESTION_TEXT
    if choice == "custom" or is_question_cancel:
        if not is_async_codex:
            n_opts = _question_option_count(action)
            if n_opts > 0:
                if is_codex:
                    _send_key_steps(dest, ["S-Left"])
                    time.sleep(0.15)
                other_key = str(n_opts + 1)
                if other_key in KEYS:
                    send_keys(dest, [other_key])
                else:
                    send_text(dest, other_key)
                time.sleep(0.15)
        submit_text(session, custom_text, target=dest, allow_ask=True)
    elif is_async_codex and _async_question_reply(action, choice) is not None:
        submit_text(session, _async_question_reply(action, choice), target=dest, allow_ask=True)
    elif choice in ("1", "2", "3", "4", "5", "6", "7", "8", "9"):
        steps = ["S-Left", choice] if is_codex else [choice]
        _send_key_steps(dest, steps)
    elif choice == "yes":
        send_keys(dest, ["y" if is_codex else "1"])
    elif choice == "always":
        send_keys(dest, ["a" if is_codex else "2"])
    else:
        send_keys(dest, ["Escape"])
    hooks.mark_responded(session)
    room.invalidate_tui_approval_cache(session)
    _mark_responded_action(session, action_id or (action.get("id") if isinstance(action, dict) else ""))
    return True


def load_asks():
    out = []
    for r in ask_store.read_raw_asks():
        entry = ask_store.normalize(r)
        owner = str(entry.get("room") or entry.get("from") or room.MAIN).strip()
        entry["room"] = owner if room.is_room(owner) else room.MAIN
        out.append(entry)
    return out


def decide_ask(body):
    ask_id = body.get("id") if isinstance(body, dict) else None
    decision = body.get("decision") if isinstance(body, dict) else None
    if not isinstance(ask_id, str) or not ASK_ID_RE.fullmatch(ask_id):
        raise ValueError("bad ask decision")
    path = ask_store.asks_path()

    def update():
        raw_asks = ask_store.read_raw_asks(path)
        item = next((r for r in raw_asks if r.get("id") == ask_id), None)
        if item is None:
            prior = next((r for r in reversed(ask_store.read_proposal_decisions()) if r.get("id") == ask_id), None)
            if prior is None:
                raise AskNotFoundError("ask not found")
            if prior.get("decision") == decision:
                return ("idempotent", None, None)
            raise room.RoomError("already decided", room.EXIT_REFUSED)
        item = ask_store.normalize(item)
        kind = item["kind"]
        if kind == "proposal" and decision not in ask_store.PROPOSAL_DECISIONS:
            raise ValueError("bad ask decision")
        if kind == "notice" and decision not in ask_store.NOTICE_DECISIONS:
            raise ValueError("bad ask decision")
        if kind == "ask" and decision not in ("yes", "no"):
            raise ValueError("bad ask decision")
        decided_at = ask_store.now_iso()
        outbox_entry = None
        if kind == "proposal" and decision == "approve_rec":
            msg = f"[deck->conductor] PROPOSAL-DECISION {ask_id} approve_rec: {item.get('recommend') or item.get('text') or ''}"
            outbox_entry = (f"{ask_id}:{decision}", room.CONDUCTOR, msg, "")
        elif kind == "ask":
            label = "YES" if decision == "yes" else "NO"
            target_room, original_closed = topics.resolve_ask_target(item)
            suffix = " (original room closed)" if original_closed else ""
            msg = f"[deck->{target_room}] ASK-DECISION {ask_id} {label}{suffix}"
            expected_ref = "" if original_closed else str(item.get("session_ref") or "")
            outbox_entry = (f"{ask_id}:{decision}", target_room, msg, expected_ref)
        if outbox_entry is not None:
            topics.enqueue_outbox(outbox_entry[0], outbox_entry[1], outbox_entry[2], session_ref=outbox_entry[3])
        ask_store.append_proposal_decision({
            "id": ask_id,
            "decision": decision,
            "kind": kind,
            "dedup_key": item.get("dedup_key") or "",
            "source_task_id": item.get("source_task_id") or "",
            "room": item.get("room") or "",
            "decided_at": decided_at,
        })
        ask_store.save_asks([r for r in raw_asks if r.get("id") != ask_id], path)
        return ("decided", item, outbox_entry)

    status, item, outbox_entry = ask_store.with_asks_lock(path, update)
    if status == "idempotent":
        return {"ok": True, "id": ask_id, "decision": decision, "idempotent": True}
    queued = False
    if outbox_entry is not None:
        flush_res = topics.flush_outbox(only_id=outbox_entry[0])
        queued = outbox_entry[0] not in flush_res.get("sent", [])
    try:
        topics.refresh_card()
    except Exception:
        pass
    out = {"ok": True, "id": ask_id, "decision": decision, "idempotent": False}
    if queued:
        out["queued"] = True
    return out


def dismiss_all_asks(body):
    kind = body.get("kind") if isinstance(body, dict) else None
    if kind not in ("proposal", "notice"):
        raise ValueError("bad dismiss-all kind")
    decision = "seen" if kind == "notice" else "dismiss"
    cleared = ask_store.clear_kind(kind, decision=decision)
    try:
        topics.refresh_card()
    except Exception:
        pass
    return {"ok": True, "kind": kind, "cleared": cleared}


def open_ask(body):
    ask_id = body.get("id") if isinstance(body, dict) else None
    raw_text = body.get("text") if isinstance(body, dict) else None
    if not isinstance(ask_id, str) or not ASK_ID_RE.fullmatch(ask_id):
        raise ValueError("bad ask id")
    if raw_text is not None and not isinstance(raw_text, str):
        raise ValueError("bad text")
    reply_text = " ".join((raw_text or "").split())
    if len(reply_text) > TEXT_MAX:
        raise ValueError("bad text")
    item = next((r for r in load_asks() if r.get("id") == ask_id), None)
    if item is None:
        raise AskNotFoundError("ask not found")
    target_room, original_closed = topics.resolve_ask_target(item, fallback_order=(room.CONDUCTOR, room.MAIN))
    if not (room.is_room(target_room) and room.tmux("has-session", "-t", f"={target_room}").returncode == 0):
        raise room.RoomError("target room is not open", room.EXIT_UNAVAILABLE)
    suffix = " (original room closed)" if original_closed else ""
    if reply_text:
        line = f"[deck->{target_room}] ASK-REPLY {ask_id} {reply_text}{suffix}"
        mode = "reply"
    else:
        summary = " ".join(str(item.get("text") or "").split())
        line = f"[deck->{target_room}] EXPLAIN {ask_id} {summary}{suffix}"
        mode = "discuss"
    delivered = bool(topics._deliver_line(target_room, line))
    queued = False
    if not delivered:
        digest = hashlib.sha256(line.encode("utf-8")).hexdigest()[:8]
        expected_ref = "" if original_closed else str(item.get("session_ref") or "")
        topics.enqueue_outbox(f"{ask_id}:{mode}:{digest}", target_room, line, session_ref=expected_ref)
        queued = True
    ask_store.update_ask(ask_id, lambda r: r.__setitem__("talk_opened_at", ask_store.now_iso()))
    out = {"ok": True, "room": target_room, "id": ask_id, "delivered": delivered, "mode": mode}
    if queued:
        out["queued"] = True
    return out


def talk_ask(body):
    ask_id = body.get("id") if isinstance(body, dict) else None
    if not isinstance(ask_id, str) or not ASK_ID_RE.fullmatch(ask_id):
        raise ValueError("bad ask id")
    item = next((r for r in load_asks() if r.get("id") == ask_id), None)
    if item is None:
        raise AskNotFoundError("ask not found")
    line = f"[deck->{room.MAIN}] PROPOSAL-TALK {ask_id} {item.get('text') or ''}"
    delivered = bool(topics._deliver_line(room.MAIN, line))
    queued = False
    if not delivered:
        topics.enqueue_outbox(f"{ask_id}:talk", room.MAIN, line)
        queued = True
    ask_store.update_ask(ask_id, lambda r: r.__setitem__("talk_opened_at", ask_store.now_iso()))
    out = {"ok": True, "room": room.MAIN, "delivered": delivered}
    if queued:
        out["queued"] = True
    return out


def cpu_percent():
    return sysinfo.cpu_percent()


def memory_percent():
    return sysinfo.memory_percent()


def disk_free_gb():
    st = os.statvfs("/")
    return round(st.f_bavail * st.f_frsize / 1e9)


def machine_load():
    readings = {}
    for name, read in (("cpu", cpu_percent), ("memory", memory_percent), ("diskFreeGb", disk_free_gb)):
        try:
            readings[name] = read()
        except (OSError, ValueError, KeyError, ZeroDivisionError):
            readings[name] = None
    return readings


def _format_usage(data):
    agents = [
        {
            "label": a.get("label", ""),
            "ok": bool(a.get("ok")),
            "stale": bool(a.get("stale")),
            "windows": [
                {"win": w.get("win", ""), "pct": w.get("pct", 0), "reset": w.get("reset", 0)}
                for w in a.get("windows", [])
            ],
        }
        for a in data.get("agents", [])
    ]
    return {"agents": agents}


def usage():
    cfg = config()
    url = cfg.get("usage_url")
    if isinstance(url, str) and url.startswith(("http://127.0.0.1:", "http://localhost:")):
        with urllib.request.urlopen(url, timeout=3) as response:
            return _format_usage(json.load(response))
    raw_file = cfg.get("usage_file")
    path = Path(raw_file).expanduser() if isinstance(raw_file, str) and raw_file else room.state_dir() / "agent-status.json"
    if path.is_file():
        return _format_usage(json.loads(path.read_text(encoding="utf-8")))
    return {"agents": []}


def image_kind(head):
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return next((ext for magic, ext in IMAGE_TYPES if head.startswith(magic)), None)


def read_exact(stream, count):
    data = stream.read(count)
    if len(data) != count:
        raise ValueError("upload cut short")
    return data


def sanitize_drop_filename(name):
    raw = (name or "").replace("\x00", "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    if raw in ("", ".", ".."):
        raise ValueError("invalid filename")
    p = Path(raw)
    ext = p.suffix.lower()
    if ext not in ALLOWED_DROP_EXTENSIONS:
        raise ValueError(f"unsupported file type: {ext or 'none'}")
    safe_stem = re.sub(r"[^\w.-]", "_", p.stem, flags=re.UNICODE).strip("._-")
    if not safe_stem:
        raise ValueError("invalid filename")
    max_stem = max(1, 120 - len(ext))
    return f"{safe_stem[:max_stem]}{ext}"


def save_drop(name, length, stream, image=False):
    max_bytes = IMAGE_MAX if image else DROP_MAX
    if length <= 0:
        raise ValueError("empty file")
    if length > max_bytes:
        raise ValueError("file too large")
    base = room.state_dir() / "drops"
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    now = time.time()
    for old in base.iterdir():
        if old.is_dir() and now - old.stat().st_mtime > DROP_KEEP_SECONDS:
            shutil.rmtree(old, ignore_errors=True)
    if image:
        head = read_exact(stream, min(length, 12))
        kind = image_kind(head)
        if not kind:
            raise ValueError("not a PNG, JPEG, GIF or WebP image")
        clean = f"paste-{os.urandom(4).hex()}.{kind}"
    else:
        clean = sanitize_drop_filename(name)
        head = read_exact(stream, min(length, 12))
    folder = base / f"{time.strftime('%Y%m%d-%H%M%S')}-{os.urandom(3).hex()}"
    folder.mkdir(mode=0o700)
    target = folder / clean
    if target.resolve().parent != folder.resolve():
        shutil.rmtree(folder, ignore_errors=True)
        raise ValueError("invalid filename")
    with os.fdopen(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
        out.write(head)
        remaining = length - len(head)
        while remaining:
            chunk = read_exact(stream, min(remaining, 1 << 20))
            out.write(chunk)
            remaining -= len(chunk)
    return str(target)


def list_dirs(path):
    home = Path.home().resolve()
    target = Path(path or home).resolve()
    if target != home and home not in target.parents:
        raise ValueError("outside home")
    names = sorted(p.name for p in target.iterdir() if p.is_dir() and not p.name.startswith(".")) if target.is_dir() else []
    return {"path": str(target), "parent": str(target.parent) if target != home else "", "dirs": names[:500]}


def frame_delta(session, frame, prev):
    if prev is not None and frame == prev:
        return None
    changed = {
        i: line
        for i, line in enumerate(frame["lines"])
        if prev is None or i >= len(prev["lines"]) or prev["lines"][i] != line
    }
    return dict(frame, room=session, lines=changed, total=len(frame["lines"]), full=prev is None)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def _allowed(self, post, content_type="application/json"):
        hosts = self.headers.get_all("Host") or []
        if len(hosts) != 1:
            return False
        try:
            host = urlsplit("//" + hosts[0]).hostname
        except ValueError:
            return False
        if host not in ALLOWED_HOSTS:
            return False
        forwarded = self.headers.get_all("X-Forwarded-For")
        direct = (not forwarded and host in {"localhost", "127.0.0.1", "::1"} and
                  ipaddress.ip_address(self.client_address[0]).is_loopback)
        if DEVICES is not None and not direct:
            if not forwarded:
                return False
            try:
                device = ipaddress.ip_address(",".join(forwarded).rsplit(",", 1)[-1].strip())
            except ValueError:
                return False
            if device not in DEVICES:
                return False
        if post:
            return (
                self.headers.get("Origin") in ALLOWED_ORIGINS
                and self.headers.get("Content-Type", "").startswith(content_type)
            )
        origin = self.headers.get("Origin")
        return origin is None or origin in ALLOWED_ORIGINS

    def _send(self, status, body, content_type="application/json; charset=utf-8", framable=False, extra=None):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "SAMEORIGIN" if framable else "DENY")
        self.send_header("Content-Security-Policy", "frame-ancestors 'self'" if framable else "frame-ancestors 'none'")
        for name, value in (extra or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def _send_json_etag(self, body):
        data = json.dumps(body, ensure_ascii=False).encode()
        etag = f'W/"{hashlib.sha256(data).hexdigest()[:16]}"'
        if self.headers.get("If-None-Match", "").strip() == etag:
            self.send_response(304)
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return
        return self._send(200, data, extra={"ETag": etag})

    def _query(self):
        return {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}

    def do_GET(self):
        if not self._allowed(post=False):
            return self._send(403, {"error": "forbidden"})
        path = urlsplit(self.path).path
        query = self._query()
        try:
            if path == "/":
                framable = query.get("embed") in {"room", "remind"}
                return self._send(200, (STATIC / "index.html").read_bytes(), STATIC_TYPES[".html"], framable=framable)
            if path == "/board":
                if not board_enabled():
                    return self._send(404, {"error": "not found"})
                csp = (
                    "default-src 'self'; script-src 'self'; style-src 'self'; "
                    "img-src 'self' data:; connect-src 'self'; frame-src 'self'; "
                    "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
                )
                return self._send(
                    200,
                    (STATIC / "board.html").read_bytes(),
                    STATIC_TYPES[".html"],
                    extra={"Content-Security-Policy": csp},
                )
            if path == "/foundry":
                if not foundry.is_enabled():
                    return self._send(404, {"error": "not found"})
                csp = (
                    "default-src 'self'; script-src 'self'; style-src 'self'; "
                    "img-src 'self' data:; connect-src 'self'; frame-src 'self'; "
                    "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
                )
                return self._send(
                    200,
                    (STATIC / "foundry.html").read_bytes(),
                    STATIC_TYPES[".html"],
                    extra={"Content-Security-Policy": csp},
                )
            if path == "/api/foundry":
                if not foundry.is_enabled():
                    return self._send(404, {"error": "not found"})
                return self._send(200, _foundry_payload())
            if path.startswith("/api/board/"):
                code, payload = board_api.handle_get(path, query, effective_action_fn=effective_action)
                return self._send(code, payload)
            if path.startswith("/static/"):
                name = path.removeprefix("/static/")
                if name == "foundry.html":
                    return self._send(404, {"error": "not found"})
                file = STATIC / name
                if not re.fullmatch(r"[a-z0-9-]+\.(html|css|js|png)", name) or not file.is_file():
                    return self._send(404, {"error": "not found"})
                return self._send(200, file.read_bytes(), STATIC_TYPES[file.suffix])
            if path == "/api/ready":
                return self._send(200, {"buildId": build_id()})
            if path == "/api/rooms":
                rows = room_rows()
                return self._send(
                    200,
                    {
                        "rooms": rows,
                        "conductor": any(r["name"] == room.CONDUCTOR for r in rows),
                        "runtime": {"os": platform.system(), "distro": os.environ.get("WSL_DISTRO_NAME", "")},
                        "clients": room.available_clients(),
                        "taskClients": room.task_clients(),
                        "taskboardEnabled": board_enabled(),
                        "foundryEnabled": foundry.is_enabled(),
                        "projectRoomsEnabled": project_rooms.is_enabled(),
                        "projectRooms": project_rooms.list_rooms() if project_rooms.is_enabled() else [],
                        "guided": bool(os.environ.get("ROOMDECK_LAUNCH_KEY")),
                        "home": str(Path.home()),
                        "commands": load_commands(),
                        "buildId": build_id(),
                        "chatView": chat.enabled(),
                    },
                )
            if path == "/api/snapshot":
                rows = room_rows()
                try:
                    usage_data = usage()
                except (OSError, ValueError):
                    usage_data = None
                return self._send_json_etag({
                    "rooms": rows,
                    "conductor": any(r["name"] == room.CONDUCTOR for r in rows),
                    "runtime": {"os": platform.system(), "distro": os.environ.get("WSL_DISTRO_NAME", "")},
                    "clients": room.available_clients(),
                    "taskClients": room.task_clients(),
                    "taskboardEnabled": board_enabled(),
                    "foundryEnabled": foundry.is_enabled(),
                    "projectRoomsEnabled": project_rooms.is_enabled(),
                    "projectRooms": project_rooms.list_rooms() if project_rooms.is_enabled() else [],
                    "guided": bool(os.environ.get("ROOMDECK_LAUNCH_KEY")),
                    "home": str(Path.home()),
                    "commands": load_commands(),
                    "buildId": build_id(),
                    "chatView": chat.enabled(),
                    "usage": usage_data,
                    "asks": load_asks(),
                    "seenNotices": ask_store.read_seen_notices(),
                    "statusCard": (room.state_dir() / "status.md").read_text(encoding="utf-8") if (room.state_dir() / "status.md").is_file() else "",
                })
            if path == "/api/asks":
                return self._send_json_etag({
                    "asks": load_asks(),
                    "seenNotices": ask_store.read_seen_notices(),
                })
            if path == "/api/chat/image":
                return self._chat_image(query)
            if path == "/api/chat/file":
                return self._chat_file(query)
            if path == "/api/chat/stream":
                return self._chat_stream(
                    chat.check_room(query.get("room", "")),
                    self.headers.get("Last-Event-ID") or query.get("last", ""),
                    want_ref=query.get("ref", "").strip(),
                )
            if path == "/api/history":
                session = room.check_session(query.get("room"))
                want_ref = query.get("ref", "").strip()
                if want_ref and not room_matches_ref(session, want_ref):
                    return self._send(409, {"error": "room closed", "gone": True})
                lines, hist_size = history_with_size(session, query.get("lines", "500"))
                if want_ref and not room_matches_ref(session, want_ref):
                    return self._send(409, {"error": "room closed", "gone": True})
                return self._send(200, {"lines": lines, "histSize": hist_size})
            if path == "/api/load":
                return self._send(200, machine_load())
            if path == "/api/usage":
                try:
                    return self._send(200, usage())
                except (OSError, ValueError):
                    return self._send(502, {"error": "usage monitor unreachable"})
            if path == "/api/dirs":
                return self._send(200, list_dirs(query.get("path")))
            if path == "/api/stream":
                rooms = [room.check_session(r) for r in dict.fromkeys(query.get("rooms", "").split(",")) if r]
                if not rooms or len(rooms) > STREAM_MAX:
                    raise ValueError("bad room list")
                win = query.get("win", "")
                win = win if WIN_RE.fullmatch(win) else uuid.uuid4().hex
                refs = parse_stream_refs(query.get("refs", ""), query.get("ref", ""), rooms)
                return self._stream(rooms, win, set(query.get("claim", "").split(",")), refs=refs)
        except (room.RoomError, ValueError) as exc:
            return self._send(400, {"error": str(exc)})
        except RuntimeError as exc:
            return self._send(502, {"error": str(exc)})
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        path = urlsplit(self.path).path
        if path == "/api/drop":
            return self._drop()
        if not self._allowed(post=True):
            return self._send(403, {"error": "forbidden"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > TEXT_MAX * 4:
                return self._send(413, {"error": "too large"})
            body = json.loads(self.rfile.read(length) or b"{}")
            if path == "/api/task":
                identity = uuid.uuid4().hex
                name = room.open_task(body.get("client"), body.get("prompt"), body.get("dir"), identity=identity)
                return self._send(200, {"room": name, "id": identity})
            if path.startswith("/api/board/"):
                code, payload = board_api.handle_post(path, body)
                return self._send(code, payload)
            if path == "/api/open":
                req_role = body.get("role")
                role = req_role if req_role in ("main", "conductor", "watch") else None
                perm_mode = body.get("permission_mode") or None
                name = room.open_room(
                    body.get("client", ""),
                    body.get("dir") or None,
                    body.get("name", ""),
                    role,
                    permission_mode=perm_mode,
                )
                ref = ""
                try:
                    match = next((r for r in room.sessions() if r.get("name") == name), None)
                    if match:
                        ref = room.room_ref(match.get("id") or "")
                except (room.RoomError, OSError, subprocess.TimeoutExpired):
                    ref = ""
                return self._send(200, {"room": name, "ref": ref})
            if path == "/api/project-rooms/wake":
                if not project_rooms.is_enabled():
                    return self._send(404, {"error": "not found"})
                allowed_keys = {"project"}
                if not isinstance(body, dict) or set(body.keys()) != allowed_keys:
                    raise ValueError("wake expects only project")
                pid = body.get("project")
                if not isinstance(pid, str) or not room.PROJECT_ID_RE.fullmatch(pid):
                    raise ValueError("invalid project id")
                return self._send(200, project_rooms.wake(pid, reason="user", by_user=True))
            if path == "/api/asks/decide":
                return self._send(200, decide_ask(body))
            if path == "/api/asks/dismiss-all":
                return self._send(200, dismiss_all_asks(body))
            if path == "/api/asks/open":
                return self._send(200, open_ask(body))
            if path == "/api/asks/talk":
                return self._send(200, talk_ask(body))
            if path == "/api/open-file":
                return self._open_file(body)
            session = room.check_session(body.get("room"))
            identity = body.get("id")
            want_ref = str(body.get("ref") or "").strip()
            is_embed = bool(body.get("embed")) or bool(want_ref)
            target = None
            if path in {"/api/keys", "/api/text", "/api/draft"}:
                target = room.input_target(session, identity)
            elif path in {"/api/submit", "/api/chat/respond"}:
                if is_embed:
                    if not identity:
                        raise room.RoomError("room identity required", code=room.EXIT_REFUSED)
                    target = room.input_target(session, identity)
                elif identity:
                    target = room.input_target(session, identity)
            if want_ref and path in {"/api/keys", "/api/text", "/api/draft", "/api/submit", "/api/chat/respond"}:
                if not target or room.room_ref(target.id) != want_ref:
                    raise room.RoomError("room was closed", code=room.EXIT_REFUSED)
            if path == "/api/draft":
                result = target.run("paste-buffer", "-p", "-d", "-b", "draft-" + identity, "-t", target.pane)
                if result.returncode:
                    raise ValueError("Draft unavailable. Reopen the task list.")
            elif path == "/api/keys":
                send_keys(target, body.get("keys"))
            elif path == "/api/text":
                send_text(target, body.get("text"), paste=body.get("paste") is True)
            elif path == "/api/submit":
                submit_text(session, body.get("text"), target=target)
            elif path == "/api/chat/respond":
                if not respond_to_action(session, body, target=target):
                    return self._send(409, {"ok": False, "stale": True, "error": "already resolved"})
            elif path == "/api/label":
                room.set_label(session, body.get("label", ""))
            elif path == "/api/resize":
                resize(session, body.get("cols", 0), body.get("rows", 0))
            elif path == "/api/redraw":
                redraw(session, body.get("cols", 0), body.get("rows", 0))
            elif path == "/api/close":
                room.input_target(session, identity)
                room.close_room(session, force=True, identity=identity)
            else:
                return self._send(404, {"error": "not found"})
            wake(session)
            return self._send(200, {"ok": True})
        except SubmitRefused as exc:
            return self._send(409, {"ok": False, "error": str(exc), "state": exc.state, "uncertain": exc.uncertain})
        except AskNotFoundError as exc:
            return self._send(404, {"ok": False, "error": str(exc)})
        except room.RoomError as exc:
            return self._send(409 if exc.code in (room.EXIT_REFUSED, room.EXIT_UNAVAILABLE) else 400, {"error": str(exc)})
        except (ValueError, TypeError) as exc:
            return self._send(400, {"error": str(exc)})
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            return self._send(502, {"error": str(exc) or "tmux failed"})

    def _drop_error(self, status, msg):
        # Unconsumed Content-Length bytes on an HTTP/1.1 keep-alive socket would desync the next request.
        self.close_connection = True
        return self._send(status, {"error": msg}, extra={"Connection": "close"})

    def _drop(self):
        if not self._allowed(post=True, content_type="application/octet-stream"):
            return self._drop_error(403, "forbidden")
        length = int(self.headers.get("Content-Length", "0") or 0)
        query = self._query()
        image = query.get("image") == "1"
        if length <= 0:
            return self._drop_error(400, "empty file")
        if length > (IMAGE_MAX if image else DROP_MAX):
            return self._drop_error(413, "file too large")
        try:
            return self._send(200, {"path": save_drop(query.get("name", ""), length, self.rfile, image)})
        except ValueError as exc:
            return self._drop_error(400, str(exc))
        except OSError as exc:
            return self._drop_error(500, str(exc))

    def _client_gone(self):
        readable, _, _ = select.select([self.connection], [], [], 0)
        if not readable:
            return False
        try:
            return self.connection.recv(1, socket.MSG_PEEK) == b""
        except OSError:
            return True

    def _event(self, payload, kind=None):
        head = f"event: {kind}\n".encode() if kind else b""
        self.wfile.write(head + b"data: " + json.dumps(payload, ensure_ascii=False).encode() + b"\n\n")
        self.wfile.flush()

    def _chat_image(self, query):
        session = chat.check_room(query.get("room", ""))
        try:
            real = chat.resolve_image(session, query.get("path", ""), chat.bind(session))
            data, content_type = chat.read_image(real)
        except chat.ImageRefused as exc:
            return self._send(exc.status, {"error": str(exc)})
        return self._send(200, data, content_type, extra={"Content-Security-Policy": "default-src 'none'; sandbox"})

    def _open_file(self, body):
        raw = body.get("url") or body.get("path") or ""
        try:
            real = chat.resolve_open_file_url(raw)
        except chat.ImageRefused as exc:
            return self._send(exc.status, {"error": str(exc)})
        cmd = sysinfo.open_file_command(real)
        if not cmd:
            return self._send(500, {"error": "no file opener available"})
        subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return self._send(200, {"ok": True, "path": str(real)})

    def _chat_file(self, query):
        session = chat.check_room(query.get("room", ""))
        try:
            real = chat.resolve_doc(session, query.get("path", ""), chat.bind(session))
            content = chat.read_doc(real)
        except chat.ImageRefused as exc:
            return self._send(exc.status, {"error": str(exc)})
        ext = real.suffix.lower()
        payload = {"name": real.name, "path": str(real), "ext": ext, "content": content}
        if ext in (".html", ".htm"):
            payload["sanitizedHtml"] = chat.sanitize_viewer_html(content)
        return self._send(200, payload, extra={"Content-Security-Policy": "default-src 'none'; sandbox"})

    @staticmethod
    def _chat_meta(tail):
        return {
            "model": tail.model,
            "effort": tail.effort,
            "permissionMode": tail.permission_mode,
            "pickerSeq": tail.picker_seq,
            "contextUsage": tail.context_usage,
        }

    def _chat_stream(self, session, last_event_id, *, want_ref=""):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        self.close_connection = True
        if want_ref and not room_matches_ref(session, want_ref):
            self._event({"room": session, "ref": want_ref}, "gone")
            return
        resume = chat.parse_event_id(last_event_id)
        tail, unbound_sent, last_ping, next_bind = None, False, time.monotonic(), 0.0
        last_action_id = None
        last_meta = None
        synthetic_cursor = 0
        try:
            while not self._client_gone():
                if want_ref and not room_matches_ref(session, want_ref):
                    self._event({"room": session, "ref": want_ref}, "gone")
                    return
                now = time.monotonic()
                if now >= next_bind:
                    next_bind = now + CHAT_BIND_SECONDS
                    info = chat.bind_info(session)
                    if want_ref and not room_matches_ref(session, want_ref):
                        self._event({"room": session, "ref": want_ref}, "gone")
                        return
                    if info is None:
                        if tail is not None or not unbound_sent:
                            self._event({"room": session}, "unbound")
                            unbound_sent, last_ping = True, now
                        tail = None
                        last_meta = None
                    elif tail is None or tail.conv != info["conv"] or tail.path != info["path"]:
                        conv = info["conv"]
                        since = resume[1] if resume and resume[0] == conv else 0
                        if since == 0:
                            fresh, events = chat.get_cached_tail(conv, cli=info["cli"], path=info["path"])
                        else:
                            fresh = chat.Tail(conv, cli=info["cli"], path=info["path"])
                            events = fresh.read(since)
                        if want_ref and not room_matches_ref(session, want_ref):
                            self._event({"room": session, "ref": want_ref}, "gone")
                            return
                        if fresh is not None and events is not None:
                            tail, resume, unbound_sent = fresh, None, False
                            action = effective_action(session, {"log_mtime": fresh.path.stat().st_mtime if fresh.path.is_file() else None, "open_turn": fresh.open_turn, "pending_action": fresh.pending_action})
                            last_action_id = action.get("id") if action else None
                            meta = self._chat_meta(fresh)
                            last_meta = json.dumps(meta, sort_keys=True)
                            syn_events, synthetic_cursor = chat.read_synthetic_events(session, synthetic_cursor, conv=conv)
                            base_events = events[-chat.BACKLOG:] if since == 0 else events
                            combined = chat.merge_events_chronologically(base_events, syn_events)[-chat.BACKLOG:] if since == 0 else (base_events + syn_events)
                            if want_ref and not room_matches_ref(session, want_ref):
                                self._event({"room": session, "ref": want_ref}, "gone")
                                return
                            self._event({"room": session, "conv": conv, "cli": fresh.cli, "openTurn": fresh.open_turn,
                                         "pendingAction": action, "reset": since == 0, **meta}, "bound")
                            self._chat_events(session, tail, combined)
                            last_ping = time.monotonic()
                elif tail is not None:
                    events = tail.read()
                    syn_events, synthetic_cursor = chat.read_synthetic_events(session, synthetic_cursor, conv=tail.conv)
                    if want_ref and not room_matches_ref(session, want_ref):
                        self._event({"room": session, "ref": want_ref}, "gone")
                        return
                    if events is None:
                        tail, next_bind = None, 0.0
                        last_meta = None
                    elif events or syn_events:
                        self._chat_events(session, tail, events + syn_events)
                        last_meta = json.dumps(self._chat_meta(tail), sort_keys=True)
                        last_ping = time.monotonic()
                    if tail is not None:
                        mtime = tail.path.stat().st_mtime if tail.path.is_file() else None
                        action = effective_action(session, {"log_mtime": mtime, "open_turn": tail.open_turn, "pending_action": tail.pending_action})
                        cur_id = action.get("id") if action else None
                        meta = self._chat_meta(tail)
                        meta_key = json.dumps(meta, sort_keys=True)
                        if want_ref and not room_matches_ref(session, want_ref):
                            self._event({"room": session, "ref": want_ref}, "gone")
                            return
                        if cur_id != last_action_id:
                            last_action_id = cur_id
                            self._event({"room": session, "pendingAction": action}, "action")
                            last_ping = time.monotonic()
                        if meta_key != last_meta:
                            last_meta = meta_key
                            self._event({"room": session, **meta}, "meta")
                            last_ping = time.monotonic()
                if time.monotonic() - last_ping > PING_SECONDS:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
                    last_ping = time.monotonic()
                time.sleep(CHAT_POLL_SECONDS)
        except (BrokenPipeError, ConnectionResetError):
            return

    def _chat_events(self, session, tail, events):
        events = chat.with_image_urls(session, tail.conv, events)
        mtime = tail.path.stat().st_mtime if tail.path.is_file() else None
        action = effective_action(session, {"log_mtime": mtime, "open_turn": tail.open_turn, "pending_action": tail.pending_action})
        payload = json.dumps({"room": session, "conv": tail.conv, "cli": tail.cli,
                              "openTurn": tail.open_turn, "pendingAction": action,
                              "events": events, **self._chat_meta(tail)}, ensure_ascii=False)
        self.wfile.write(f"id: {tail.event_id()}\nevent: chat\ndata: {payload}\n\n".encode())
        self.wfile.flush()

    def _stream(self, rooms, win, claims, *, refs=None):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        self.close_connection = True
        refs = refs or {}
        live_rooms = []
        for session in rooms:
            want_ref = refs.get(session, "")
            if want_ref and not room_matches_ref(session, want_ref):
                self._event({"room": session, "ref": want_ref}, "gone")
                continue
            live_rooms.append(session)
        if not live_rooms:
            return
        event = threading.Event()
        ticket = StreamTicket(win, event)
        sessions, started = [], []
        sent, failed, last_ping = {}, set(), time.monotonic()
        try:
            sessions, moved = take_rooms(ticket, live_rooms, claims)
            subscribe(event, sessions)
            for session in sessions:
                watch_start(session)
                started.append(session)
            for session in moved:
                self._event({"room": session}, "moved")
            while not self._client_gone():
                event.clear()
                with wakeups_lock:
                    lost = [s for s in sessions if s in ticket.lost]
                for session in lost:
                    sessions.remove(session)
                    unsubscribe(event, [session])
                    if session in started:
                        started.remove(session)
                        watch_end(session)
                    sent.pop(session, None)
                    self._event({"room": session}, "moved")
                for session in list(sessions):
                    want_ref = refs.get(session, "")
                    if want_ref and not room_matches_ref(session, want_ref):
                        sessions.remove(session)
                        unsubscribe(event, [session])
                        drop_rooms(ticket, [session])
                        if session in started:
                            started.remove(session)
                            watch_end(session)
                        sent.pop(session, None)
                        self._event({"room": session, "ref": want_ref}, "gone")
                        continue
                    try:
                        frame = snapshot(session)
                    except (RuntimeError, subprocess.TimeoutExpired) as exc:
                        if session not in failed:
                            failed.add(session)
                            sent.pop(session, None)
                            self._event({"room": session, "error": str(exc)}, "failure")
                        continue
                    if want_ref and not room_matches_ref(session, want_ref):
                        sessions.remove(session)
                        unsubscribe(event, [session])
                        drop_rooms(ticket, [session])
                        if session in started:
                            started.remove(session)
                            watch_end(session)
                        sent.pop(session, None)
                        self._event({"room": session, "ref": want_ref}, "gone")
                        continue
                    failed.discard(session)
                    payload = frame_delta(session, frame, sent.get(session))
                    if payload is None:
                        continue
                    self._event(payload)
                    sent[session], last_ping = frame, time.monotonic()
                if not sessions:
                    return
                if time.monotonic() - last_ping > PING_SECONDS:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
                    last_ping = time.monotonic()
                event.wait(FRAME_SECONDS)
        except (BrokenPipeError, ConnectionResetError, subprocess.TimeoutExpired):
            return
        finally:
            unsubscribe(event, sessions)
            drop_rooms(ticket, sessions)
            for session in started:
                watch_end(session)


class DeckHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    # The stdlib default of 5 drops connections during parallel page loads.
    request_queue_size = 128


MAINTENANCE_INTERVAL_SECONDS = 15


def conductor_maintenance_loop(stop_event):
    """Background loop for opt-in conductor automation (no-op when all options are OFF)."""
    while not stop_event.wait(MAINTENANCE_INTERVAL_SECONDS):
        try:
            conductor_step.maintenance_tick()
        except Exception:  # noqa: BLE001
            continue


def main(first_room=False):
    stop_event = threading.Event()
    threading.Thread(target=conductor_maintenance_loop, args=(stop_event,), daemon=True).start()
    server = DeckHTTPServer((HOST, PORT), Handler)
    try:
        with server:
            if first_room and not room.sessions():
                room.open_first_shell()
            server.serve_forever()
    finally:
        stop_event.set()


if __name__ == "__main__":
    main()
