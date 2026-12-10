#!/usr/bin/env python3
"""room: open, list, classify, attach and close RoomDeck tmux rooms."""

import hashlib
import tempfile
import uuid
import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

MAIN = "main"
WATCH = "watch"
FIXED = (MAIN, WATCH)
WORK = tuple(f"room-{n}" for n in range(1, 100))
ROOM_RE = re.compile(r"^(main|watch|room-[1-9][0-9]?)$")
SESSION_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
NAME_MAX = 60
SUMMARY_MAX = 40

CLIENTS = {
    "claude": ["claude"],
    "codex": ["codex"],
    "agy": ["agy"],
    "grok": ["grok"],
    "gemini": ["gemini"],
    "shell": [],
}
SHELLS = {"bash", "zsh", "sh", "fish"}
STATES = {
    "working": "Working",
    "input": "Input",
    "approval": "Approval",
    "ended": "Ended",
    "failed": "Failed",
    "unknown": "Unknown",
    "standby": "Idle",
}
TROUBLE_LABELS = {
    "missing": "This AI is not installed. Install it in the same place you start RoomDeck, then press Check again.",
    "login": "This AI is waiting for you to sign in. Open the terminal and follow its login steps.",
    "quota": "This AI has used up its allowance. Wait for it to reset, or check the plan on the provider’s site. Other tasks keep running.",
    "timeout": "This AI took too long to respond. Other tasks keep running. Open the terminal or try again.",
    "failed": "This AI stopped unexpectedly. Open the terminal to read the last message. Other tasks keep running.",
}
LOGIN_RE = re.compile(
    r"not logged in|not authenticated|please log ?in|please sign in|sign in to(?:\s|$)|invalid api key|"
    r"authentication required|unauthori[sz]ed|please run .{0,40}\blogin\b",
    re.I,
)
QUOTA_RE = re.compile(
    r"\bquota\b|rate[- ]limit|usage limit|credit balance|too many requests|"
    r"hit your limit|out of credits|resource exhausted|exceeded your",
    re.I,
)
TIMEOUT_RE = re.compile(r"timed? out|deadline exceeded", re.I)
MISSING_RE = re.compile(r"command not found|\bnot found \(127\)|: not found\b", re.I)

WRAPPER = """cd "$1" || exit
mode="$2"
export PATH="$3"
shift 3
if [ "$mode" = task ]; then
    tmux set-option -p -t "$TMUX_PANE" remain-on-exit on || exit 1
fi
tmux set-option -p -t "$TMUX_PANE" @roomdeck_agent_exit ""
tmux set-option -p -t "$TMUX_PANE" @roomdeck_agent_started "$(date +%s%N)"
"$@"
agent_rc=$?
tmux set-option -p -t "$TMUX_PANE" @roomdeck_agent_exit "$agent_rc"
if [ "$mode" = task ]; then exit "$agent_rc"; fi
exec "${SHELL:-bash}" """.strip()

# tmux 3.5 prints ASCII control bytes in -F output as octal text (\037), so a tab
# is used. Room names, ids and labels cannot contain tabs.
FIELD_SEP = "\t"
EXIT_INVALID, EXIT_REFUSED, EXIT_UNAVAILABLE, EXIT_TMUX = 2, 3, 4, 5

NUMBERED_RE = re.compile(r"^\s*(?:[❯›>]\s*)?\d\.\s")
POINTED_RE = re.compile(r"^\s*[❯›>]\s*\d\.\s")
TRUST_HEADER_RE = re.compile(r"Do you trust the contents of this (?:directory|project)\?")
TRUST_CHOICE_RE = re.compile(r"\b(?:Yes, proceed|Yes, I trust this folder)\b")
ARROW_CONFIRM_RE = re.compile(r"↑/↓\s+Navigate\s*·\s*enter\s+Confirm")
ARROW_SELECTED_RE = re.compile(r"^\s*[❯›>]\s+\S")
APPROVAL_BOTTOM_LINES = 12


class RoomError(Exception):
    def __init__(self, message, code):
        super().__init__(message)
        self.code = code


def state_dir():
    return Path(os.environ.get("ROOMDECK_STATE") or Path.home() / ".local/state/roomdeck")


def socket_path():
    return os.environ.get("ROOMDECK_TMUX_SOCKET", "")


def config():
    path = os.environ.get("ROOMDECK_CONFIG") or Path.home() / ".config/roomdeck/config.json"
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def clients():
    try:
        extra = config().get("rooms", {}).get("clients", {})
        custom = {k: v for k, v in extra.items() if isinstance(v, list) and all(isinstance(a, str) for a in v)}
    except AttributeError:
        custom = {}
    table = dict(CLIENTS)
    table.update(custom)
    return table


def client_path():
    paths = [*os.get_exec_path(), str(Path.home() / ".local/bin"), str(Path.home() / ".npm-global/bin"),
             "/opt/homebrew/bin", "/usr/local/bin", "/home/linuxbrew/.linuxbrew/bin"]
    return os.pathsep.join(dict.fromkeys(paths))


def available_clients():
    return sorted(name for name, argv in clients().items() if not argv or shutil.which(argv[0], path=client_path()))


def tmux(*args, input_text=None):
    sock = socket_path()
    env = dict(os.environ, LC_ALL="C.UTF-8")
    if sock:
        env.pop("TMUX", None)
    base = ["tmux", "-S", sock] if sock else ["tmux"]
    return subprocess.run([*base, *args], capture_output=True, text=True, input=input_text, env=env, timeout=10)


def check_room(room):
    if not ROOM_RE.match(room or ""):
        raise RoomError(f"invalid room name: {room!r}", EXIT_INVALID)
    return room


def check_session(name):
    if not SESSION_RE.match(name or ""):
        raise RoomError(f"invalid session name: {name!r}", EXIT_INVALID)
    return name


def clean_label(name):
    label = "".join(ch for ch in (name or "").strip() if ch.isprintable())
    return label[:NAME_MAX]


def check_dir(path):
    if not path or not os.path.isabs(path) or not os.path.isdir(path):
        raise RoomError(
            "That folder was not found. Leave it blank, or enter a full Linux path starting with /.",
            EXIT_INVALID,
        )
    return os.path.realpath(path)


def session_identity(identity, pid, sid, created):
    if re.fullmatch(r"[0-9a-f]{32}", identity):
        return identity
    return hashlib.sha256(f"{pid}:{sid}:{created}".encode()).hexdigest()[:32]


@dataclass(frozen=True)
class InputTarget:
    session: str
    pane: str
    condition: str

    def run(self, *args):
        result = tmux("if-shell", "-F", "-t", self.pane, self.condition,
                      shlex.join(args), "display-message -p room-changed")
        if result.stdout.rstrip() == "room-changed" or "can't find pane" in result.stderr:
            raise RoomError("The room changed before input arrived.", EXIT_UNAVAILABLE)
        return result


def input_target(name, identity):
    check_session(name)
    result = tmux("display-message", "-p", "-t", f"={name}:",
                  "#{session_name} #{pid} #{session_id} #{session_created} #{pane_id} #{ROOMDECK_ID}")
    fields = result.stdout.rstrip("\n").split(" ")
    if len(fields) == 6:
        current, pid, sid, created, pane, token = fields
        if current == name and session_identity(token, pid, sid, created) == identity:
            condition = ("#{==:#{ROOMDECK_ID}," + token + "}" if token == identity else
                         "#{==:#{pid}/#{session_id}/#{session_created}," + f"{pid}/{sid}/{created}" + "}")
            return InputTarget(sid, pane, condition)
    raise RoomError("This room has changed. Reopen it from the task list.", EXIT_UNAVAILABLE)


def sessions():
    result = tmux(
        "list-sessions",
        "-F",
        FIELD_SEP.join(
            ["#{session_name}", "#{ROOMDECK_ID}", "#{pid}", "#{session_id}", "#{session_created}", "#{pane_current_path}", "#{@room_parent}", "#{@room_label}", "#{@room_summary}"]
        ),
    )
    if result.returncode:
        return []
    rows = []
    for line in result.stdout.splitlines():
        parts = line.split(FIELD_SEP, 8)
        if len(parts) == 9:
            name, identity, pid, sid, created, cwd, parent, label, summary = parts
            rows.append(
                {
                    "name": name,
                    "id": session_identity(identity, pid, sid, created),
                    "created": created,
                    "cwd": cwd,
                    "parent": parent,
                    "label": label,
                    "summary": summary,
                    "room": bool(ROOM_RE.match(name)),
                }
            )
    return rows


def parse_kind_env(out):
    text = out.strip()
    return text.removeprefix("COCKPIT_KIND=") if text.startswith("COCKPIT_KIND=") else ""


def kind_of(session):
    return parse_kind_env(tmux("show-environment", "-t", f"={session}", "COCKPIT_KIND").stdout)


def caller_session():
    pane = os.environ.get("TMUX_PANE", "")
    caller_socket = os.environ.get("TMUX", "").split(",")[0]
    if not pane or not caller_socket or (socket_path() and os.path.realpath(caller_socket) != os.path.realpath(socket_path())):
        return ""
    result = tmux("display-message", "-p", "-t", pane, "#{session_name}")
    return result.stdout.strip() if result.returncode == 0 else ""


def open_room(client, directory=None, name="", role=None):
    table = clients()
    if client not in table:
        raise RoomError("Choose an AI that is installed on this computer.", EXIT_INVALID)
    return _open_room(client, table[client], directory, name, role)


DRAFT_CLIENTS = ("codex", "claude")


def task_clients():
    table = clients()
    return [key for key in DRAFT_CLIENTS if table[key] == CLIENTS[key] and shutil.which(key, path=client_path())]


def open_task(client, prompt=None, directory=None, *, identity=None):
    table = clients()
    if client not in table or client == "shell":
        raise RoomError("Choose an AI that is installed on this computer.", EXIT_INVALID)
    if prompt is not None:
        if client not in task_clients():
            raise RoomError("This AI has its own input screen. Open the terminal and type the request there.", EXIT_INVALID)
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 4000 or "\0" in prompt:
            raise RoomError("Enter a request of 1 to 4000 characters.", EXIT_INVALID)
    if directory:
        directory = check_dir(directory)
    else:
        root = state_dir() / "work"
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        directory = tempfile.mkdtemp(dir=root, prefix="task-")
    return _open_room(client, table[client], directory, "", None, keep_output=True, draft=prompt, identity=identity)


def open_first_shell():
    return _open_room("shell", [], None, "", "main")


def _open_room(client, argv, directory, name, role, *, keep_output=False, draft=None, identity=None):
    directory = check_dir(directory or str(Path.home()))
    if argv and not shutil.which(argv[0], path=client_path()):
        raise RoomError(
            "This AI is not installed on this computer. Install it, then press Check again.",
            EXIT_INVALID,
        )
    label = clean_label(name)
    candidates = {"main": (MAIN,), "watch": (WATCH,)}.get(role, WORK)
    identity = identity or uuid.uuid4().hex
    parent = caller_session()
    launch = ["bash", "-c", WRAPPER, "_", directory, "task" if keep_output else "terminal", client_path(), *argv]
    command = ["--", shlex.join(launch) + " "] if argv else []
    for room in candidates:
        result = tmux(
            "new-session",
            "-d",
            "-s",
            room,
            "-c",
            directory + "/." if directory.endswith(";") else directory,
            "-x",
            "220",
            "-y",
            "50",
            "-e",
            f"COCKPIT_KIND={client}",
            "-e",
            f"PATH={client_path()}",
            "-e",
            f"ROOMDECK_ID={identity}",
            *command,
        )
        if result.returncode == 0:
            tmux("set-option", "-t", f"={room}:", "@room_parent", parent)
            try:
                set_label(room, label or (f"依頼{room.removeprefix('room-')}" if keep_output else ""))
                if draft is not None:
                    result = tmux("load-buffer", "-b", "draft-" + identity, "-", input_text=draft)
                    if result.returncode:
                        raise RoomError("Cannot prepare request draft.", EXIT_TMUX)
            except Exception:
                target = input_target(room, identity)
                target.run("kill-session", "-t", target.session)
                raise
            return room
        if "duplicate session" not in result.stderr:
            raise RoomError(result.stderr.strip() or "tmux new-session failed", EXIT_TMUX)
    raise RoomError(
        f"{candidates[0]} is already open" if role in ("main", "watch")
        else "No free slot. Close a finished task from the list, then try again.",
        EXIT_UNAVAILABLE,
    )


def pane_facts(session):
    result = tmux(
        "display-message",
        "-p",
        "-t",
        f"={session}:",
        FIELD_SEP.join(["#{pane_dead}", "#{pane_current_command}", "#{@roomdeck_agent_started}",
                        "#{@roomdeck_agent_exit}", "#{pane_dead_status}"]),
    )
    if result.returncode:
        raise RoomError(result.stderr.strip() or f"room not found: {session}", EXIT_UNAVAILABLE)
    dead, command, started, code, dead_status = (result.stdout.rstrip("\n").split(FIELD_SEP) + [""] * 5)[:5]
    return {"dead": dead == "1", "command": command, "started": started, "exit": code or (dead_status if dead == "1" else "")}


def waiting_for_approval(screen):
    lines = [line for line in screen.splitlines() if line.strip()][-APPROVAL_BOTTOM_LINES:]
    if any(POINTED_RE.match(line) for line in lines) and sum(bool(NUMBERED_RE.match(line)) for line in lines) >= 2:
        return True
    if any(TRUST_HEADER_RE.search(line) for line in lines) and any(TRUST_CHOICE_RE.search(line) for line in lines):
        return True
    if any(ARROW_CONFIRM_RE.search(line) for line in lines) and any(ARROW_SELECTED_RE.match(line) for line in lines):
        return True
    return False


def base_client(kind):
    head = (kind or "").split("-", 1)[0]
    return head if head in {"codex", "agy", "claude", "grok"} else kind


def classify_client(screen, kind, command=""):
    if kind == "shell" and command in {"codex", "agy", "claude", "grok"}:
        kind = command
    kind = base_client(kind)
    lines = screen.rstrip().splitlines()
    footer = "\n".join(lines[-5:])
    if kind == "codex":
        if "tab to queue message" in footer or any(
            re.match(r"^\s*• .+\([^\n]*esc to interrupt\)", line) for line in lines[-12:]
        ):
            return "running"
        if (
            "← for agents" in footer
            and any(re.match(r"^\s*\S+ .*Context \d+% left", line, re.I) for line in lines[-5:])
            and any(re.match(r"^\s*› ", line) for line in lines[-8:])
        ):
            return "waiting"
    if kind == "agy":
        if re.search(r"^\s*esc to cancel\b[^\n]*\bGemini ", footer, re.M):
            return "running"
        if lines and re.search(r"\bGemini\b", lines[-1]):
            if re.search(r"\b[1-9]\d*\s+task\(s\)(?=\s|$)", lines[-1]) or any(
                re.match(r"^\s*●\s+\[\d\d:\d\d:\d\d\].*\brunning\b", line) for line in lines[-6:-1]
            ):
                return "running"
            if any(re.search(r"↑/↓\s+Navigate\s*·\s*enter\s+Confirm", line) for line in lines[-6:-1]):
                return "waiting"
            if len(lines) >= 4 and re.fullmatch(r"\s*─+\s*", lines[-2]):
                for idx in range(len(lines) - 3, max(0, len(lines) - 9), -1):
                    if re.match(r"^\s*>(?:\s|$)", lines[idx]) and re.fullmatch(r"\s*─+\s*", lines[idx - 1]):
                        return "waiting"
    if kind == "grok":
        if re.search(r"^\s*╰─.*\bGrok\b.*─╯\s*$", footer, re.M):
            if "Ctrl+c:cancel" in footer or any(re.search(r"\[stop\]\s*$", line) for line in lines[-8:]):
                return "running"
            if any(re.match(r"^\s*│\s*❯(?:\s|│|$)", line) for line in lines[-8:]):
                return "waiting"
        if "Grok Build" in footer and any("Do you trust the contents of this directory?" in line for line in lines[-12:]):
            return "waiting"
    if kind == "claude":
        if "esc to interrupt" in footer or any(re.match(r"^\s*\S\s\S+…\s\(", line) for line in lines[-12:]):
            return "running"
        if re.search(r"Do you want to proceed\?|Esc to cancel", footer):
            return "waiting"
        if re.search(r"bypass permissions|shift\+tab to cycle|\? for shortcuts", footer) and any(
            re.match(r"^\s*❯", line) for line in lines[-8:]
        ):
            return "waiting"
    return "unknown"


def classify_screen(screen, kind, facts):
    if facts["dead"] or (facts["started"] and facts["exit"] != ""):
        return "failed" if facts["exit"] not in ("", "0") else "ended"
    if waiting_for_approval(screen):
        return "approval"
    state = classify_client(screen, kind, facts["command"])
    if state == "running":
        return "working"
    if state == "waiting":
        return "input"
    if kind == "shell" and facts["command"] in SHELLS:
        return "input"
    return "unknown"


def explain_trouble(screen, facts, state=""):
    text = screen or ""
    if facts.get("exit") == "127" or MISSING_RE.search(text):
        return "missing"
    if QUOTA_RE.search(text):
        return "quota"
    if LOGIN_RE.search(text):
        return "login"
    if TIMEOUT_RE.search(text):
        return "timeout"
    if state == "failed":
        return "failed"
    return ""


def inspect(session):
    check_session(session)
    facts = pane_facts(session)
    screen = tmux("capture-pane", "-p", "-t", f"={session}:")
    if screen.returncode:
        raise RoomError(screen.stderr.strip() or "capture-pane failed", EXIT_TMUX)
    kind = kind_of(session)
    state = classify_screen(screen.stdout, kind, facts)
    trouble = explain_trouble(screen.stdout, facts, state)
    if state == "unknown" and trouble == "login":
        state = "approval"
    return state, trouble, kind


def classify(session):
    return inspect(session)[0]


def close_room(room, force=False, identity=None):
    check_room(room)
    if tmux("has-session", "-t", f"={room}").returncode:
        raise RoomError(f"room not found: {room}", EXIT_UNAVAILABLE)
    if not force and not tmux("show-options", "-v", "-t", f"={room}:", "@room_close_ok").stdout.strip():
        raise RoomError(f"{room} has no closing mark; use --force", EXIT_REFUSED)
    if identity is None:
        identity = next((r["id"] for r in sessions() if r["name"] == room), None)
    target = input_target(room, identity)
    inbox = state_dir() / "inbox" / room
    if inbox.is_dir() and any(inbox.iterdir()):
        archive = state_dir() / "archive" / f"{room}-{time.strftime('%Y%m%dT%H%M%S')}"
        archive.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(inbox), str(archive))
    result = target.run("kill-session", "-t", target.session)
    if result.returncode:
        raise RoomError(result.stderr.strip() or "kill-session failed", EXIT_TMUX)

    if identity:
        tmux("delete-buffer", "-b", "draft-" + identity)


def mark_closed(room=None, clear=False):
    room = check_room(room or caller_session())
    if room in FIXED:
        raise RoomError(f"{room} is never closed by a mark", EXIT_REFUSED)
    mark = ["-u", "-t", f"={room}:", "@room_close_ok"] if clear else ["-t", f"={room}:", "@room_close_ok", time.strftime("%Y-%m-%dT%H:%M:%S")]
    result = tmux("set-option", *mark)
    if result.returncode:
        raise RoomError(result.stderr.strip() or f"room not found: {room}", EXIT_UNAVAILABLE)
    return room


def _set_room_option(room, option, value):
    result = tmux("set-option", *(["-F", "-t", f"={room}:", option, value.replace("#", "##") + "#{?1,,}"] if value else ["-u", "-t", f"={room}:", option]))
    if result.returncode:
        raise RoomError(result.stderr.strip() or f"room not found: {room}", EXIT_UNAVAILABLE)
    return value


def set_label(room, text):
    check_session(room)
    return _set_room_option(room, "@room_label", clean_label(text))


def set_summary(room, text):
    check_session(room)
    return _set_room_option(room, "@room_summary", clean_label(text)[:SUMMARY_MAX])


def attach(room):
    check_session(room)
    sock = socket_path()
    os.execvp("tmux", ["tmux", "-S", sock, "attach", "-t", f"={room}"] if sock else ["tmux", "attach", "-t", f"={room}"])


def main(argv=None):
    parser = argparse.ArgumentParser(prog="room")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("open")
    p.add_argument("client")
    p.add_argument("--dir")
    p.add_argument("--name", default="")
    p.add_argument("--detach", action="store_true")
    p.add_argument("--role", choices=["main", "watch"])
    p = sub.add_parser("ls")
    p.add_argument("--all", action="store_true")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("attach")
    p.add_argument("room")
    p = sub.add_parser("classify")
    p.add_argument("room")
    p = sub.add_parser("close")
    p.add_argument("room")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("mark-closed")
    p.add_argument("room", nargs="?")
    p.add_argument("--clear", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.cmd == "open":
            room = open_room(args.client, args.dir, args.name, args.role)
            if not args.detach and sys.stdout.isatty():
                print(room, flush=True)
                attach(room)
            print(room)
        elif args.cmd == "ls":
            rows = [dict(r, client=kind_of(r["name"])) for r in sessions() if args.all or r["room"]]
            if args.json:
                print(json.dumps(rows, ensure_ascii=False))
            for r in [] if args.json else rows:
                print("\t".join([r["name"], r["client"] or "-", r["cwd"], r["label"]]))
        elif args.cmd == "attach":
            attach(args.room)
        elif args.cmd == "classify":
            state = classify(args.room)
            print(f"{state}\t{STATES[state]}")
        elif args.cmd == "close":
            close_room(args.room, args.force)
        elif args.cmd == "mark-closed":
            print(mark_closed(args.room, args.clear))
    except RoomError as exc:
        print(f"room: {exc}", file=sys.stderr)
        return exc.code
    except subprocess.TimeoutExpired:
        print("room: The terminal took too long to respond. Try again.", file=sys.stderr)
        return EXIT_TMUX
    return 0


if __name__ == "__main__":
    sys.exit(main())
