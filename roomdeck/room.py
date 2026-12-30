#!/usr/bin/env python3
"""room: open, list, classify, attach and close RoomDeck tmux rooms."""

import hashlib
import tempfile
import uuid
import argparse
import hashlib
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

from . import hooks

MAIN = "main"
CONDUCTOR = "conductor"
WATCH = "watch"
FIXED = (MAIN, CONDUCTOR, WATCH)
WORK = tuple(f"room-{n}" for n in range(1, 100))
PROJECT_ID_RE = re.compile(r"^proj_([0-9a-f]{12})$")
PROJECT_ROOM_RE = re.compile(r"^pj-[0-9a-f]{12}$")
ROOM_RE = re.compile(r"^(main|conductor|watch|room-[1-9][0-9]?|pj-[0-9a-f]{12})$")


def is_project_room(name):
    return bool(PROJECT_ROOM_RE.fullmatch(name or ""))


def project_room_name(project_id):
    match = PROJECT_ID_RE.fullmatch(project_id or "")
    if not match:
        raise RoomError(f"invalid project id: {project_id!r}", EXIT_INVALID)
    return f"pj-{match.group(1)}"


def project_id_from_room(name):
    if not is_project_room(name):
        return ""
    return f"proj_{name.removeprefix('pj-')}"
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

FIELD_SEP = "\x1f"
EXIT_INVALID, EXIT_REFUSED, EXIT_UNAVAILABLE, EXIT_TMUX = 2, 3, 4, 5
SESSION_REF_FORMAT = "#{session_id}:#{pane_id}:#{@roomdeck_agent_started}"
SESSION_REF_RE = re.compile(r"^\$\d+:%\d+:(\d+)?$")

_TUI_CLI_NAMES = {"codex", "claude", "agy", "grok"}
CLI_INPUT_PROFILES = {
    "codex": {"settle_s": 0.02, "paste_settle_s": 0.15, "enter_pause_s": 0.25, "submit_key": "Enter", "verify_submit": False, "max_enter_attempts": 1, "retry_wait_s": 0.1},
    "claude": {"settle_s": 0.02, "paste_settle_s": 0.08, "submit_key": "Enter", "verify_submit": False, "max_enter_attempts": 1, "retry_wait_s": 0.1},
    "agy": {"settle_s": 0.02, "paste_settle_s": 0.08, "submit_key": "Enter", "verify_submit": False, "max_enter_attempts": 1, "retry_wait_s": 0.1},
    "grok": {"settle_s": 0.04, "paste_settle_s": 0.15, "submit_key": "Enter", "verify_submit": False, "max_enter_attempts": 1, "retry_wait_s": 0.1},
}
_DEFAULT_INPUT_PROFILE = {"settle_s": 0.1, "paste_settle_s": 0.2, "submit_key": "Enter", "verify_submit": False, "max_enter_attempts": 1, "retry_wait_s": 0.3}
PERMISSION_MODES = {
    "claude": {
        "default": (),
        "acceptEdits": ("--permission-mode", "acceptEdits"),
        "plan": ("--permission-mode", "plan"),
        "auto": ("--permission-mode", "auto"),
        "bypassPermissions": ("--permission-mode", "bypassPermissions"),
        "dontAsk": ("--permission-mode", "dontAsk"),
        "manual": ("--permission-mode", "manual"),
    },
    "codex": {
        "default": (),
        "workspace-write": ("-s", "workspace-write", "-a", "on-request"),
        "read-only": ("-s", "read-only", "-a", "on-request"),
        "danger-full-access": ("-s", "danger-full-access", "-a", "never"),
    },
    "agy": {
        "default": (),
        "auto": ("--mode", "auto"),
        "accept-edits": ("--mode", "accept-edits"),
        "plan": ("--mode", "plan"),
    },
}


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
    bin_dir = str(Path(__file__).resolve().parents[1] / "bin")
    paths = [bin_dir, *os.get_exec_path(), str(Path.home() / ".local/bin"), str(Path.home() / ".npm-global/bin"),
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


def is_room(name):
    return bool(ROOM_RE.match(name or ""))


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
        raise RoomError(f"folder must be an existing absolute path: {path!r}", EXIT_INVALID)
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


def room_ref(identity):
    """Return a short non-reversible identifier for one life of a room."""
    raw = str(identity or "")
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12] if raw else ""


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


def permission_mode_args(client, permission_mode):
    """Return validated CLI flags for the requested launch permission mode."""
    if not permission_mode:
        return []
    base = base_client(client)
    table = PERMISSION_MODES.get(base)
    if not table or permission_mode not in table:
        raise RoomError(f"unsupported permission_mode {permission_mode!r} for {client!r}", EXIT_INVALID)
    return list(table[permission_mode])


def open_room(client, directory=None, name="", role=None, *, permission_mode=None, project_id=None):
    table = clients()
    if client not in table:
        raise RoomError(f"unknown client: {client!r}", EXIT_INVALID)
    return _open_room(
        client,
        table[client],
        directory,
        name,
        role,
        permission_mode=permission_mode,
        project_id=project_id,
    )


DRAFT_CLIENTS = ("codex", "claude")


def task_clients():
    table = clients()
    return [key for key in DRAFT_CLIENTS if table[key] == CLIENTS[key] and shutil.which(key, path=client_path())]


def open_task(client, prompt=None, directory=None, *, identity=None):
    table = clients()
    if client not in table or client == "shell":
        raise RoomError("Choose an installed AI.", EXIT_INVALID)
    if prompt is not None:
        if client not in task_clients():
            raise RoomError("Open this AI terminal to enter a request.", EXIT_INVALID)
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


def _open_room(client, argv, directory, name, role, *, keep_output=False, draft=None, identity=None, permission_mode=None, project_id=None):
    directory = check_dir(directory or str(Path.home()))
    label = clean_label(name)
    if role == "project":
        candidates = (project_room_name(project_id),)
    else:
        candidates = {"main": (MAIN,), "conductor": (CONDUCTOR,), "watch": (WATCH,)}.get(role, WORK)
    identity = identity or uuid.uuid4().hex
    parent = caller_session()
    base = base_client(client)
    effective_role = hooks.normalize_role(role) if role is not None else "worker"
    cfg_path = str(hooks.config_path())
    extra = []
    if base == "claude":
        extra.extend(["--settings", str(hooks.claude_settings_path(role=role))])
    elif base == "codex":
        extra.extend(hooks.codex_hook_args())
    elif base == "agy" and hooks.is_full_stack_mode() and effective_role:
        extra.extend(["--prompt-interactive", f"Read {hooks.role_card_path(effective_role)}, then wait."])
    perm_args = permission_mode_args(client, permission_mode)
    full_argv = [*argv, *extra, *perm_args] if argv else []
    launch = ["bash", "-c", WRAPPER, "_", directory, "task" if keep_output else "terminal", client_path(), *full_argv]
    command = ["--", shlex.join(launch) + " "] if full_argv else []
    for room in candidates:
        hooks.clear_hook(room)
        hooks.clear_session(room)
        env_args = [
            "-e", f"COCKPIT_KIND={client}",
            "-e", f"ROOMDECK_ROOM={room}",
            "-e", f"ROOMDECK_HOOK_DIR={hooks.hooks_dir()}",
            "-e", f"ROOMDECK_CONFIG={cfg_path}",
            "-e", f"PATH={client_path()}",
            "-e", f"ROOMDECK_ID={identity}",
        ]
        if effective_role:
            env_args.extend(["-e", f"ROOMDECK_ROLE={effective_role}"])
        if role == "project" and project_id:
            env_args.extend(["-e", f"ROOMDECK_PROJECT={project_id}"])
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
            *env_args,
            *command,
        )
        if result.returncode == 0:
            tmux("set-option", "-t", f"={room}:", "@room_parent", parent)
            try:
                set_label(room, label or (f"Task {room.removeprefix('room-')}" if keep_output else ""))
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
        f"{candidates[0]} is already open" if (role in FIXED or role == "project") else "No free room. Close a task from the task list.",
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


def base_client(kind):
    if not isinstance(kind, str):
        return ""
    text = kind.strip()
    head = text.split("-", 1)[0]
    return head if head in {"codex", "agy", "claude", "grok"} else text


def effective_client(session):
    """Resolve the active CLI client, checking the running pane command for shell rooms."""
    try:
        kind = base_client(kind_of(session))
    except Exception:
        return ""
    if not isinstance(kind, str):
        return ""
    if kind in _TUI_CLI_NAMES:
        return kind
    if kind in ("", "shell"):
        try:
            cmd = base_client(pane_facts(session).get("command", ""))
        except Exception:
            cmd = ""
        if isinstance(cmd, str) and cmd in _TUI_CLI_NAMES:
            return cmd
    return kind


def input_profile(client):
    return CLI_INPUT_PROFILES.get(base_client(client), _DEFAULT_INPUT_PROFILE)


def should_paste_text(text):
    """True when text needs paste-buffer instead of tmux send-keys -l."""
    return "\n" in text or "\r" in text or text.endswith(";") or len(text) > 200


def session_ref(room):
    result = tmux("display-message", "-p", "-t", f"={check_session(room)}:", SESSION_REF_FORMAT)
    ref = result.stdout.strip()
    return ref if result.returncode == 0 and SESSION_REF_RE.fullmatch(ref) else ""


_TUI_APPROVAL_CACHE = {}
_TUI_APPROVAL_TTL = 1.5
_TUI_UPDATE_PROMPT_CACHE = {}
_TUI_HOOK_PROMPT_RE = re.compile(r"Hook\s+PreToolUse:(?P<tool>[A-Za-z0-9_.-]+)?\s+requires confirmation")
_TUI_PROCEED_RE = re.compile(r"(?:Do you want to proceed\?|Would you like to (?P<codex_kind>run|make) the following\b)")
_TUI_OPTION1_RE = re.compile(r"^\s*(?:[│|]\s*)?(?:❯|>)?\s*1\.\s*Yes\b")
_TUI_OPTION2_RE = re.compile(r"^\s*(?:[│|]\s*)?2\.\s+")
_CODEX_UPDATE_OPT1_RE = re.compile(r"^\s*(?:[│|]\s*)?(?:[❯>›]\s*)?1\.\s*Update now\b", re.I)
_CODEX_UPDATE_OPT2_RE = re.compile(r"^\s*(?:[│|]\s*)?(?:[❯>›]\s*)?2\.\s*Skip\b", re.I)


def _is_codex_update_prompt(text):
    if not text:
        return False
    lines = [ln.strip(" │|\t\r") for ln in text.splitlines()]
    non_empty = [ln for ln in lines if ln and not set(ln) <= set("╭╮╰╯─━ ")]
    tail = non_empty[-20:]
    opt1_idx = None
    for idx, ln in enumerate(tail):
        if _CODEX_UPDATE_OPT1_RE.match(ln):
            opt1_idx = idx
        elif opt1_idx is not None and idx <= opt1_idx + 2 and _CODEX_UPDATE_OPT2_RE.match(ln):
            return True
    return False


def detect_codex_update_prompt(session, *, fresh=False):
    """Detect Codex startup update prompt ('1. Update now' / '2. Skip') with short TTL cache."""
    now = time.monotonic()
    if not fresh:
        cached = _TUI_UPDATE_PROMPT_CACHE.get(session)
        if cached and (now - cached[0]) < _TUI_APPROVAL_TTL:
            return cached[1]
    result = tmux("capture-pane", "-p", "-J", "-t", f"={session}:", "-S", "-35")
    found = _is_codex_update_prompt(result.stdout) if result.returncode == 0 and result.stdout else False
    if len(_TUI_UPDATE_PROMPT_CACHE) > 64:
        _TUI_UPDATE_PROMPT_CACHE.clear()
    _TUI_UPDATE_PROMPT_CACHE[session] = (now, found)
    return found


def invalidate_tui_approval_cache(session):
    _TUI_APPROVAL_CACHE.pop(session, None)
    _TUI_UPDATE_PROMPT_CACHE.pop(session, None)


def _parse_tui_approval(text, *, cli="claude"):
    lines = [ln.strip(" │|\t\r") for ln in text.splitlines()]
    non_empty = [ln for ln in lines if ln and not set(ln) <= set("╭╮╰╯─━─ ")]
    tail = non_empty[-15:]
    hook_idx = None
    proceed_idx = None
    opt1_idx = None
    opt2_idx = None
    tool = ""
    for idx, ln in enumerate(tail):
        m = _TUI_HOOK_PROMPT_RE.search(ln)
        if m:
            hook_idx = idx
            tool = (m.group("tool") or "").strip()
        pm = _TUI_PROCEED_RE.search(ln)
        if pm:
            proceed_idx = idx
            if not tool and pm.group("codex_kind"):
                tool = "Edit" if pm.group("codex_kind") == "make" else "Bash"
        if _TUI_OPTION1_RE.match(ln):
            opt1_idx = idx
        elif opt1_idx is not None and opt2_idx is None and _TUI_OPTION2_RE.match(ln):
            opt2_idx = idx
    anchor = hook_idx if hook_idx is not None else proceed_idx
    if anchor is None or opt1_idx is None or opt2_idx is None:
        return None
    if not (1 <= opt1_idx - anchor <= 6):
        return None
    if not (opt1_idx < opt2_idx <= opt1_idx + 2):
        return None
    if len(tail) - opt1_idx > 5:
        return None
    summary = ""
    end_idx = proceed_idx if proceed_idx is not None and proceed_idx > anchor and hook_idx is not None else opt1_idx
    for ln in tail[anchor + 1:end_idx]:
        if ln:
            summary = ln[:140]
            break
    if not summary:
        summary = tail[anchor][:140]
    tool_name = tool or "Bash"
    fp = f"{tool_name}:{summary}"
    digest = hashlib.sha1(fp.encode("utf-8")).hexdigest()[:12]
    return {
        "kind": "permission_approval",
        "id": f"tui:{digest}",
        "cli": cli or "claude",
        "tool": tool_name,
        "summary": summary,
        "source": "tui",
    }


def detect_tui_approval(session, *, cli="", open_turn=None, fresh=False):
    """Detect active CLI TUI confirmation prompts on open_turn panes with short TTL cache."""
    if open_turn is not True:
        return None
    resolved_cli = base_client(cli) if cli else ""
    if resolved_cli and resolved_cli not in ("claude", "codex", "agy"):
        return None
    now = time.monotonic()
    if not fresh:
        cached = _TUI_APPROVAL_CACHE.get(session)
        if cached and (now - cached[0]) < _TUI_APPROVAL_TTL:
            return cached[1]
    result = tmux("capture-pane", "-p", "-J", "-t", f"={session}:", "-S", "-35")
    parsed = _parse_tui_approval(result.stdout, cli=resolved_cli or "claude") if result.returncode == 0 and result.stdout else None
    if len(_TUI_APPROVAL_CACHE) > 64:
        _TUI_APPROVAL_CACHE.clear()
    _TUI_APPROVAL_CACHE[session] = (now, parsed)
    return parsed


def classify_from(session, *, facts=None, kind=None, status=None, pane_count=1, check=True):
    """Classify a room's state using tmux pane facts, transcript logs, and hook events."""
    from . import chat
    if check:
        check_session(session)
    if pane_count > 1:
        return "unknown"
    facts = facts if facts is not None else pane_facts(session)
    if facts["dead"] or (facts["started"] and facts["exit"] != ""):
        return "failed" if facts["exit"] not in ("", "0") else "ended"
    kind = kind if kind is not None else kind_of(session)
    status = status if status is not None else chat.room_status(session)
    open_turn = status.get("open_turn") if status.get("bound") else None
    approval = hooks.effective_approval(session, status.get("log_mtime"), open_turn)
    if not status.get("bound") and approval and (time.time() - float(approval.get("ts") or 0)) > 300:
        approval = None
    pending = status.get("pending_action")
    if approval or (isinstance(pending, dict) and pending.get("kind") == "plan_approval"):
        return "approval"
    if isinstance(pending, dict) and pending.get("kind") == "question":
        return "input"
    if status.get("bound"):
        if status.get("open_turn"):
            if detect_tui_approval(session, cli=status.get("cli") or kind, open_turn=True):
                return "approval"
            return "working"
        return "input"
    hook = hooks.read_hook(session)
    if hook and hook.get("status") in ("approval", "working", "input"):
        if hook["status"] == "approval" and not approval:
            return "input"
        return hook["status"]
    if kind == "shell" and facts["command"] in SHELLS:
        return "input"
    if (base_client(kind) in _TUI_CLI_NAMES and facts["started"]) or base_client(facts["command"]) in _TUI_CLI_NAMES:
        cli_name = base_client(kind) if base_client(kind) in _TUI_CLI_NAMES else base_client(facts["command"])
        if cli_name == "codex" and detect_codex_update_prompt(session):
            return "approval"
        return "input"
    return "unknown"


def classify(session):
    """Classify a room's state using tmux pane facts, transcript logs, and hook events."""
    return classify_from(session)


_AUTO_READY_CLIENTS = frozenset({"claude", "codex", "agy"})


def readiness_reason(session):
    """Return '' when session may receive automatic input, else a short block reason."""
    from . import chat
    if tmux("has-session", "-t", f"={session}").returncode != 0:
        return "missing"
    try:
        facts = pane_facts(session)
    except Exception:
        return "unknown"
    if facts["dead"] or (facts["started"] and facts["exit"] != ""):
        return "failed" if facts["exit"] not in ("", "0") else "ended"
    kind = kind_of(session)
    cli = base_client(kind)
    if cli not in _AUTO_READY_CLIENTS:
        return "unsupported_client"
    try:
        status = chat.room_status(session)
    except Exception:
        return "unknown"
    if status.get("pending_action"):
        return "pending_action"
    try:
        state = classify_from(session, facts=facts, kind=kind, status=status)
    except Exception:
        return "unknown"
    if state in ("ended", "failed", "unknown", "approval"):
        return state
    if cli in ("claude", "codex"):
        if not hooks.read_session(session):
            return "not_started"
    elif cli == "agy":
        if not status.get("bound"):
            return "not_started"
    return ""


def is_ready_for_input(session):
    """True only when an AI room is running, started, and free of blocking dialogs."""
    return readiness_reason(session) == ""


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
    hooks.clear_hook(room)
    hooks.clear_session(room)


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


def send_text(room, text, *, enter=True):
    check_session(room)
    if not isinstance(text, str) or not text or "\0" in text:
        raise RoomError("send requires non-empty text without NUL bytes", EXIT_INVALID)
    if "\n" in text or len(text) > 500:
        buf = f"send-{uuid.uuid4().hex[:12]}"
        loaded = tmux("load-buffer", "-b", buf, "-", input_text=text)
        if loaded.returncode:
            raise RoomError(loaded.stderr.strip() or "load-buffer failed", EXIT_TMUX)
        pasted = tmux("paste-buffer", "-p", "-d", "-b", buf, "-t", f"={room}:")
        if pasted.returncode:
            tmux("delete-buffer", "-b", buf)
            raise RoomError(pasted.stderr.strip() or "paste-buffer failed", EXIT_TMUX)
    else:
        sent = tmux("send-keys", "-t", f"={room}:", "-l", "--", text)
        if sent.returncode:
            raise RoomError(sent.stderr.strip() or "send-keys failed", EXIT_TMUX)
    if enter:
        pause = 0.25
        kind = tmux("show-environment", "-t", f"={room}", "COCKPIT_KIND")
        if kind.returncode == 0 and "=" in kind.stdout:
            cli_name = base_client(kind.stdout.strip().split("=", 1)[1])
            prof = CLI_INPUT_PROFILES.get(cli_name, _DEFAULT_INPUT_PROFILE)
            pause = max(float(prof.get("enter_pause_s") or 0), float(prof.get("paste_settle_s") or 0), 0.05)
        time.sleep(pause)
        cr = tmux("send-keys", "-t", f"={room}:", "Enter")
        if cr.returncode:
            raise RoomError(cr.stderr.strip() or "send-keys Enter failed", EXIT_TMUX)
    return True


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
    p.add_argument("--role", choices=["main", "conductor", "watch"])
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
    p = sub.add_parser("send")
    p.add_argument("room")
    p.add_argument("text")
    p.add_argument("--no-enter", action="store_true")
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
        elif args.cmd == "send":
            send_text(args.room, args.text, enter=not args.no_enter)
    except RoomError as exc:
        print(f"room: {exc}", file=sys.stderr)
        return exc.code
    except subprocess.TimeoutExpired:
        print("room: tmux timed out", file=sys.stderr)
        return EXIT_TMUX
    return 0


if __name__ == "__main__":
    sys.exit(main())
