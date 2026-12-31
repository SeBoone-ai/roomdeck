"""Install and launch RoomDeck from an extracted source tree on a POSIX host."""

import argparse
import errno
import fcntl
import hashlib
import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
DATA = (Path.home() / ".local/share/roomdeck").resolve()
CURRENT = DATA / "current"
VERSIONS = DATA / "versions"
STATE = Path(os.environ.get("ROOMDECK_STATE") or Path.home() / ".local/state/roomdeck").resolve()
CONTROL = STATE / "web.sock"
FILES = (
    "install.py",
    "launch.sh",
    "launch.ps1",
    "bin/deck-hook",
    "bin/roomdeck-ask",
    "bin/roomdeck-board",
    "bin/roomdeck-conductor-step",
    "bin/roomdeck-project",
    "bin/roomdeck-room",
    "bin/roomdeck-topics",
    "roomdeck/__init__.py",
    "roomdeck/ask_store.py",
    "roomdeck/board/__init__.py",
    "roomdeck/board/api.py",
    "roomdeck/board/artifacts.py",
    "roomdeck/board/links.py",
    "roomdeck/board/metrics.py",
    "roomdeck/board/reader.py",
    "roomdeck/board/state.py",
    "roomdeck/board/store.py",
    "roomdeck/chat.py",
    "roomdeck/conductor_notices.py",
    "roomdeck/conductor_step.py",
    "roomdeck/foundry.py",
    "roomdeck/foundry_flow.py",
    "roomdeck/hooks.py",
    "roomdeck/idle_handover.py",
    "roomdeck/project_rooms.py",
    "roomdeck/roles/conductor.md",
    "roomdeck/roles/project.md",
    "roomdeck/roles/talk.md",
    "roomdeck/roles/worker.md",
    "roomdeck/room.py",
    "roomdeck/server.py",
    "roomdeck/sysinfo.py",
    "roomdeck/topics.py",
    "roomdeck/chatlog/__init__.py",
    "roomdeck/chatlog/agy.py",
    "roomdeck/chatlog/claude.py",
    "roomdeck/chatlog/codex.py",
    "roomdeck/static/index.html",
    "roomdeck/static/board.html",
    "roomdeck/static/board.js",
    "roomdeck/static/board.css",
    "roomdeck/static/chat.js",
    "roomdeck/static/deck.js",
    "roomdeck/static/deck.css",
    "roomdeck/static/display.js",
    "roomdeck/static/foundry.html",
    "roomdeck/static/foundry.js",
    "roomdeck/static/foundry-live.js",
    "roomdeck/static/foundry-side.js",
    "roomdeck/static/foundry.css",
    "roomdeck/static/room-shared.css",
    "roomdeck/static/room-ui.js",
    "roomdeck/static/themes.js",
    "roomdeck/static/theme-fx.js",
    "roomdeck/static/try.html",
    "roomdeck/static/tasks.html",
    "roomdeck/static/tasks.js",
    "roomdeck/static/tasks.css",
    "skills/roomdeck-talk/SKILL.md",
    "skills/roomdeck-conductor/SKILL.md",
    "skills/roomdeck-project/SKILL.md",
    "skills/roomdeck-worker/SKILL.md",
)
SKILLS = ("roomdeck-talk", "roomdeck-conductor", "roomdeck-project", "roomdeck-worker")
FULL_STACK_DEFAULTS = {
    "stack": {"mode": "full"},
    "taskboard": {"enabled": True},
    "foundry": {"enabled": True},
    "project_rooms": {"enabled": True, "idle_minutes": 30, "max_awake": 3},
    "conductor": {
        "auto_step": True,
        "notice_window_seconds": 180,
        "orphan_idle_seconds": 1800,
        "idle_handover_close": {"enabled": True, "idle_minutes": 30, "answer_minutes": 15},
    },
}
PRIOR_SKILL_HASHES = {
    "roomdeck-talk": {
        "1a6d7ac8b0f7542e37fdda36c8b85a503119f789adec1c4797b27d427856dacd",
        "ea925bfff8032ae9af6110ad5f5d6ff3ff042523b40e286956c49c97c8c81a33",
    },
    "roomdeck-conductor": {
        "bee440557eef7898f5469af94505d970cedf5167bd36e778174dee5060c7beb1",
        "8237824b150b0c0f48e9c31df5a7e72bd15da5d42285c9df9d2e430d4af72a85",
        "f3bb02d2e7cc6873adccaed1160b3bebf4e0e5523ab348e8f348d5d6e4874901",
    },
    "roomdeck-worker": {
        "2c7198b9686d7957ca61233185fb2ec8b3df13ea6c59c9502485ea6cea9b0486",
        "8bc14301573e76e350b5c6eabb4617bcba67eaaddf78e5741f030bcfb91058d6",
        "9c2493c28dbbb658ff67134d0fc7497469abe1186de03dc1059bf6ef5e6a9602",
    },
}


def digest(folder):
    total = hashlib.sha256()
    for name in FILES:
        total.update(hashlib.sha256((folder / name).read_bytes()).digest())
    return total.hexdigest()


def stage():
    wanted = digest(SOURCE)
    if CURRENT.is_symlink() and CURRENT.resolve().parent == VERSIONS:
        try:
            if digest(CURRENT) == wanted:
                return CURRENT.resolve()
        except FileNotFoundError:
            pass
    folder = Path(tempfile.mkdtemp(prefix=wanted[:12] + "-", dir=VERSIONS))
    try:
        for name in FILES:
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SOURCE / name, target)
            if name.startswith("bin/"):
                os.chmod(target, 0o755)
        if digest(folder) != wanted:
            raise ValueError("source changed during copy")
    except BaseException:
        shutil.rmtree(folder)
        raise
    return folder


def control(*args):
    return subprocess.run(["tmux", "-f", "/dev/null", "-S", str(CONTROL), *args],
                          capture_output=True, text=True, timeout=8)


LAUNCH_ENV = ("ROOMDECK_PORT", "ROOMDECK_HOST", "ROOMDECK_CONFIG", "ROOMDECK_STATE",
              "ROOMDECK_TMUX_SOCKET", "PATH", "ROOMDECK_LAUNCH_KEY", "ROOMDECK_BUILD_ID")


def running():
    if not CONTROL.exists():
        return None
    proc = control("list-sessions", "-F", "#{session_name}")
    if proc.returncode:
        if "no server running" in proc.stderr or "Connection refused" in proc.stderr:
            return None
        raise ValueError(proc.stderr.strip())
    if proc.stdout.strip() != "web":
        raise ValueError(f"Unexpected tmux sessions on {CONTROL}. Choose a separate ROOMDECK_STATE.")
    path = Path(control("display-message", "-p", "-t", "=web:", "#{pane_current_path}").stdout.strip())
    if path.parent != VERSIONS:
        raise ValueError(f"Unrecognized web process on {CONTROL}")
    values = {}
    for key in LAUNCH_ENV:
        line = control("show-environment", "-t", "=web", key).stdout.rstrip("\n")
        if not line.startswith(key + "="):
            raise ValueError(f"Unrecognized web session on {CONTROL}")
        values[key] = line.partition("=")[2]
    return path, values


def origin(port):
    return f"http://127.0.0.1:{port}"


def ready(values):
    conn = http.client.HTTPConnection("127.0.0.1", int(values["ROOMDECK_PORT"]), timeout=1)
    try:
        conn.request("GET", "/api/ready", headers={"Origin": origin(values["ROOMDECK_PORT"])})
        res = conn.getresponse()
        return res.status == 200 and json.loads(res.read(1024)).get("buildId") == values["ROOMDECK_BUILD_ID"]
    except (OSError, ValueError, AttributeError, http.client.HTTPException):
        return False
    finally:
        conn.close()


def ensure_free(port):
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", port))
            sock.listen()
        except OSError as exc:
            if exc.errno == errno.EADDRINUSE:
                raise ValueError(f"{origin(port)} is occupied. Set ROOMDECK_PORT to an unused port and repeat.") from exc
            raise


def stop_web():
    result = control("kill-session", "-t", "=web")
    if result.returncode:
        raise ValueError(result.stderr.strip())


def _config_raw_path():
    return Path(os.environ.get("ROOMDECK_CONFIG") or Path.home() / ".config/roomdeck/config.json")


def _atomic_write_config(target, text, mode=0o600):
    resolved = Path(os.path.realpath(str(target)))
    resolved.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp_name = tempfile.mkstemp(dir=resolved.parent, prefix=".config-")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, resolved)
    finally:
        tmp.unlink(missing_ok=True)


def _read_config_obj(path):
    raw = path.read_text(encoding="utf-8")
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise ValueError(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return data, raw


def _backup_config(path):
    resolved = Path(os.path.realpath(str(path)))
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    backup = resolved.with_name(f"{resolved.name}.bak-{stamp}")
    mode = resolved.stat().st_mode & 0o777
    shutil.copyfile(resolved, backup)
    os.chmod(backup, mode)
    return backup


def _merge_missing(target, defaults, prefix="", kept_false=None):
    for key, val in defaults.items():
        full_key = f"{prefix}.{key}" if prefix else key
        if key not in target:
            target[key] = json.loads(json.dumps(val))
        elif isinstance(val, dict) and isinstance(target[key], dict):
            _merge_missing(target[key], val, full_key, kept_false)
        elif val is True and target[key] is False and kept_false is not None:
            kept_false.append(full_key)


def is_fresh_install(cfg_path):
    if cfg_path.exists() or cfg_path.is_symlink():
        return False
    if CURRENT.exists() or CURRENT.is_symlink():
        return False
    if STATE.is_dir() and any(STATE.iterdir()):
        return False
    return True


def _write_fresh_config(cfg_path, mode):
    payload = FULL_STACK_DEFAULTS if mode == "full" else {"stack": {"mode": "simple"}}
    cfg_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        fd = os.open(str(cfg_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(payload, indent=2) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    return True


def _read_stack_mode(cfg_path):
    if not cfg_path.exists():
        return ""
    try:
        data, _ = _read_config_obj(cfg_path)
    except (OSError, ValueError):
        return ""
    stack = data.get("stack")
    if isinstance(stack, dict):
        mode = str(stack.get("mode") or "").strip().lower()
        if mode in ("full", "simple"):
            return mode
    return ""


def _apply_stack_config(cfg_path, *, want_full=False, want_simple=False, conductor=False):
    if conductor:
        return _read_stack_mode(cfg_path)
    if is_fresh_install(cfg_path):
        mode = "simple" if want_simple else "full"
        _write_fresh_config(cfg_path, mode)
        return _read_stack_mode(cfg_path)
    if want_full:
        if not cfg_path.exists():
            _write_fresh_config(cfg_path, "full")
            return "full"
        data, _ = _read_config_obj(cfg_path)
        mode = Path(os.path.realpath(str(cfg_path))).stat().st_mode & 0o777
        _backup_config(cfg_path)
        kept_false = []
        _merge_missing(data, FULL_STACK_DEFAULTS, kept_false=kept_false)
        if not isinstance(data.get("stack"), dict):
            data["stack"] = {}
        data["stack"]["mode"] = "full"
        _atomic_write_config(cfg_path, json.dumps(data, indent=2) + "\n", mode=mode)
        for key in kept_false:
            print(f"Kept {key}=false from your config")
        if isinstance(data.get("taskboard"), dict) and data["taskboard"].get("enabled") is False:
            print("Project rooms stay inactive while taskboard.enabled=false.")
        return "full"
    if want_simple:
        if not cfg_path.exists():
            _write_fresh_config(cfg_path, "simple")
            return "simple"
        data, _ = _read_config_obj(cfg_path)
        mode = Path(os.path.realpath(str(cfg_path))).stat().st_mode & 0o777
        _backup_config(cfg_path)
        if not isinstance(data.get("stack"), dict):
            data["stack"] = {}
        data["stack"]["mode"] = "simple"
        _atomic_write_config(cfg_path, json.dumps(data, indent=2) + "\n", mode=mode)
        return "simple"
    return _read_stack_mode(cfg_path)


def _has_ai_client(folder, values):
    env_keys = ("ROOMDECK_STATE", "ROOMDECK_TMUX_SOCKET", "ROOMDECK_CONFIG", "PATH")
    saved = {k: os.environ.get(k) for k in env_keys}
    inserted = str(folder) not in sys.path
    if inserted:
        sys.path.insert(0, str(folder))
    try:
        for k in env_keys:
            os.environ[k] = values[k]
        from roomdeck import room
        avail = room.available_clients()
        return any(c != "shell" for c in avail)
    finally:
        if inserted and str(folder) in sys.path:
            sys.path.remove(str(folder))
        for k, prev in saved.items():
            if prev is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = prev


def settings(port):
    config = _config_raw_path().resolve()
    raw = config.read_bytes() if config.exists() else b"{}"
    cfg = json.loads(raw)
    if not isinstance(cfg, dict) or not isinstance(cfg.get("site", {}), dict):
        raise ValueError(f"Expected an object in {config}")
    site = cfg.get("site", {})
    hosts = site.get("hosts", ["127.0.0.1"])
    origins = site.get("origins", [origin(port)])
    if (not isinstance(hosts, list) or "127.0.0.1" not in hosts
            or not isinstance(origins, list) or origin(port) not in origins):
        raise ValueError(f"{config} must permit host 127.0.0.1 and origin {origin(port)}")
    rooms = Path(os.environ.get("ROOMDECK_TMUX_SOCKET") or STATE / "rooms.sock").resolve()
    if rooms == CONTROL.resolve() or (rooms.exists() and CONTROL.exists() and rooms.samefile(CONTROL)):
        raise ValueError("Room and web control sockets must differ")
    values = dict(ROOMDECK_PORT=str(port), ROOMDECK_HOST="127.0.0.1", ROOMDECK_CONFIG=str(config),
                  ROOMDECK_STATE=str(STATE), ROOMDECK_TMUX_SOCKET=str(rooms), PATH=os.environ["PATH"])
    signature = hashlib.sha256(raw + json.dumps(values, sort_keys=True).encode()).hexdigest()
    return dict(values, ROOMDECK_LAUNCH_KEY=signature, ROOMDECK_BUILD_ID=uuid.uuid4().hex)


def start(folder, values, *, no_first_room=False):
    env_values = dict(values, ROOMDECK_NO_FIRST_ROOM="1") if no_first_room else values
    args = [arg for k, v in env_values.items() for arg in ("-e", f"{k}={v}")]
    result = control("new-session", "-d", "-s", "web", "-c", str(folder), *args,
                     "--", sys.executable, "-I", "-B", str(folder / "install.py"), "--serve")
    if result.returncode:
        raise ValueError(result.stderr.strip())
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if ready(values):
            return
        if control("has-session", "-t", "=web").returncode:
            break
        time.sleep(0.1)
    raise ValueError(f"Startup at {origin(values['ROOMDECK_PORT'])} failed. See {STATE / 'server.log'}")


def stop_candidate(build_id):
    result = control("list-sessions", "-F", "#{session_name} #{session_id} #{ROOMDECK_BUILD_ID}")
    if result.returncode:
        if not CONTROL.exists() or any(msg in result.stderr for msg in ("no server running", "Connection refused", "No such file")):
            return
        raise ValueError(result.stderr.strip())
    for line in result.stdout.splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[0] == "web" and fields[2] == build_id:
            sid = fields[1]
            result = control("if-shell", "-F", "-t", sid, "#{==:#{ROOMDECK_BUILD_ID}," + build_id + "}",
                             f"kill-session -t '{sid}'")
            if result.returncode:
                raise ValueError(result.stderr.strip())


def install_skills(home=None):
    """Copy bundled RoomDeck skills, refreshing only unmodified prior shipped versions."""
    if os.environ.get("ROOMDECK_SKIP_SKILLS") == "1":
        return []
    base = Path(home) if home is not None else Path.home()
    roots = [base / ".agents" / "skills"]
    if (base / ".claude").is_dir():
        roots.append(base / ".claude" / "skills")
    installed = []
    for root in roots:
        for name in SKILLS:
            src = SOURCE / "skills" / name / "SKILL.md"
            dst = root / name / "SKILL.md"
            if not src.is_file() or dst.is_symlink():
                continue
            src_bytes = src.read_bytes()
            src_hash = hashlib.sha256(src_bytes).hexdigest()
            if dst.exists():
                dst_hash = hashlib.sha256(dst.read_bytes()).hexdigest()
                if dst_hash == src_hash or dst_hash not in PRIOR_SKILL_HASHES.get(name, ()):
                    continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            installed.append(str(dst))
    return installed


def ensure_conductor_rooms(folder, values, client=None):
    """Open main and conductor rooms for opt-in Conductor Mode if not already running."""
    env_keys = ("ROOMDECK_STATE", "ROOMDECK_TMUX_SOCKET", "ROOMDECK_CONFIG", "PATH")
    saved = {k: os.environ.get(k) for k in env_keys}
    inserted = str(folder) not in sys.path
    if inserted:
        sys.path.insert(0, str(folder))
    try:
        for k in env_keys:
            os.environ[k] = values[k]
        from roomdeck import room, topics
        avail = room.available_clients()
        if client:
            if client not in avail:
                raise ValueError(f"Client {client!r} is not available (found: {', '.join(avail)})")
            chosen = client
        else:
            chosen = next((c for c in ("claude", "codex", "agy") if c in avail), "shell")
        existing = {r["name"] for r in room.sessions()}
        home_dir = str(Path.home())
        if "main" not in existing:
            room.open_room(chosen, home_dir, role="main")
        if "conductor" not in existing:
            room.open_room(chosen, home_dir, role="conductor")
        topics.refresh_card()
        return chosen
    finally:
        if inserted and str(folder) in sys.path:
            sys.path.remove(str(folder))
        for k, prev in saved.items():
            if prev is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = prev


def install(stop, *, conductor=False, want_full=False, want_simple=False, client=None):
    old = running()
    if stop:
        if old:
            stop_web()
        print("RoomDeck web server stopped." if old else "RoomDeck web server is already stopped.")
        return
    port = int(os.environ.get("ROOMDECK_PORT", "7691"))
    if not 1 <= port <= 65535:
        raise ValueError("ROOMDECK_PORT must be between 1 and 65535")
    cfg_path = _config_raw_path()
    stack_mode = _apply_stack_config(cfg_path, want_full=want_full, want_simple=want_simple, conductor=conductor)
    values = settings(port)
    if not old or old[1]["ROOMDECK_PORT"] != str(port):
        ensure_free(port)
    if CURRENT.is_symlink():
        if CURRENT.resolve().parent != VERSIONS:
            raise ValueError(f"Unexpected installation link at {CURRENT}")
    elif CURRENT.exists():
        raise ValueError(f"User-owned path at {CURRENT}. Move it before installing.")
    folder = stage()
    install_skills()
    if conductor:
        opens_pair = True
    elif stack_mode == "full":
        if _has_ai_client(folder, values):
            opens_pair = True
        else:
            opens_pair = False
            print("No AI client found. Opening a shell in main. Install claude, codex, or agy, then rerun sh launch.sh.")
    else:
        opens_pair = False
    if (old and folder == old[0] and values["ROOMDECK_LAUNCH_KEY"] == old[1]["ROOMDECK_LAUNCH_KEY"]
            and ready(old[1])):
        if opens_pair:
            ensure_conductor_rooms(folder, old[1], client=client)
            print("Conductor Mode rooms ready: main, conductor")
        print(f"RoomDeck already running: {origin(port)}/")
        return

    if old:
        stop_web()
    link = DATA / (".current-" + uuid.uuid4().hex)
    try:
        start(folder, values, no_first_room=opens_pair)
        if CURRENT.resolve() != folder:
            link.symlink_to(folder)
            link.replace(CURRENT)
    except Exception as exc:
        stop_candidate(values["ROOMDECK_BUILD_ID"])
        if old:
            try:
                start(*old)
            except (OSError, ValueError, subprocess.SubprocessError) as recovery:
                raise ValueError(f"{exc}. Previous server restart failed: {recovery}. Rerun sh {CURRENT / 'launch.sh'}") from exc
            raise ValueError(f"{exc}. Previous server restored at {origin(old[1]['ROOMDECK_PORT'])}/") from exc
        raise
    finally:
        link.unlink(missing_ok=True)
    if opens_pair:
        ensure_conductor_rooms(folder, values, client=client)
        print("Conductor Mode rooms ready: main, conductor")
    print(f"RoomDeck ready: {origin(port)}/")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stop", action="store_true")
    parser.add_argument("--conductor", action="store_true",
                        help="open main and conductor rooms for Talk/Conductor/Worker mode")
    parser.add_argument("--full", action="store_true",
                        help="enable the full stack (Talk, Conductor, TaskBoard, Foundry, project rooms)")
    parser.add_argument("--simple", action="store_true",
                        help="run single-room simple mode without opening conductor")
    parser.add_argument("--client", default="",
                        help="AI client for --conductor rooms (default: auto-detect)")
    args = parser.parse_args()
    conductor = args.conductor or os.environ.get("ROOMDECK_CONDUCTOR") == "1"
    if sum(bool(flag) for flag in (conductor, args.full, args.simple)) > 1:
        raise ValueError("--full, --simple, and --conductor cannot be combined.")
    if not shutil.which("tmux"):
        raise ValueError("RoomDeck requires tmux 3.2 or newer in this environment.")
    version = subprocess.run(["tmux", "-V"], capture_output=True, text=True, timeout=5)
    match = re.match(r"tmux (?:next-)?(\d+)\.(\d+)", version.stdout)
    if version.returncode or not match or tuple(map(int, match.groups())) < (3, 2):
        raise ValueError("Install tmux 3.2 or newer in the environment running RoomDeck.")
    VERSIONS.mkdir(mode=0o700, parents=True, exist_ok=True)
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (DATA / "install.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        install(args.stop, conductor=conductor, want_full=args.full, want_simple=args.simple, client=args.client or None)


if __name__ == "__main__":
    if sys.argv[1:] == ["--serve"]:
        with (STATE / "server.log").open("a") as log:
            os.dup2(log.fileno(), 2)
        sys.path.insert(0, str(SOURCE))
        from roomdeck import server
        server.main(first_room=os.environ.get("ROOMDECK_NO_FIRST_ROOM") != "1")
    else:
        try:
            main()
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            sys.exit(f"RoomDeck: {error}")
