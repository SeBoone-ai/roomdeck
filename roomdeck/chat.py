"""Chat view for Talk: side-reads the CLI's own transcript and serves the images it mentions.

Read-only. Input still goes through tmux (/api/text, /api/submit); nothing here writes to a room.
"""

from collections import deque
import copy
from html import escape as _html_escape
from html.parser import HTMLParser
import json
import os
import re
import sqlite3
import stat
import threading
import time
from pathlib import Path

from . import hooks, room
from .chatlog import agy, claude, codex

IMAGE_MAX = 20 * 1024 * 1024
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
DOC_MAX = 1024 * 1024
DOC_EXTS = {".md", ".markdown", ".html", ".htm"}
IMAGE_TYPES = ((b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpg"), (b"GIF87a", "gif"), (b"GIF89a", "gif"))
CONTENT_TYPES = {"png": "image/png", "jpg": "image/jpeg", "gif": "image/gif", "webp": "image/webp"}
_CSS_IMPORT_RE = re.compile(r"@import\s+(?:url\s*\([^)]*\)|[\"'][^\"']*[\"'])\s*;?", re.I)
_CSS_DANGEROUS_RE = re.compile(r"(?:expression\s*\(|javascript\s*:|vbscript\s*:|url\s*\(\s*['\"]?\s*(?:https?:|//|javascript:|data:text/html))", re.I)
_DROP_WITH_BODY_TAGS = {"script", "iframe", "object", "embed", "applet", "noscript", "foreignobject"}
_DROP_VOID_TAGS = {"base", "meta", "link", "form", "input", "button", "textarea", "select"}
_URL_ATTRS = {"href", "src", "action", "formaction", "xlink:href", "poster", "data"}
_EXT_SRC_TAGS = {"img", "source", "video", "audio", "track"}
_VOID_HTML_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
# Hidden folders under an allowed root stay closed (.ssh, .git, .env...), except the one agy uploads into.
OPEN_DOT_DIRS = {".user_uploaded"}
SECRET_PARTS = re.compile(r"^(secrets?|credentials.*|\.env.*|id_[a-z0-9_]+)$", re.I)
CONV_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
EVENT_ID_RE = re.compile(rf"({CONV_RE.pattern}):(\d{{1,15}})")
BACKLOG = 400
PATH_MAX = 4096


class ImageRefused(Exception):
    def __init__(self, message, status=403):
        super().__init__(message)
        self.status = status


def enabled():
    section = room.config().get("chat_view")
    return not (isinstance(section, dict) and section.get("enabled") is False)


def agy_home():
    return Path(os.environ.get("ROOMDECK_AGY_HOME") or Path.home() / ".gemini/antigravity-cli")


def claude_home():
    return Path(os.environ.get("ROOMDECK_CLAUDE_HOME") or os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def codex_home():
    return Path(os.environ.get("ROOMDECK_CODEX_HOME") or os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def workspace():
    return Path(os.environ.get("ROOMDECK_WORKSPACE") or Path.home())


def check_room(session):
    room.check_session(session)
    if not enabled():
        raise room.RoomError(f"chat view is not available for {session}", room.EXIT_INVALID)
    return session


def pane_facts(session):
    result = room.tmux("display-message", "-p", "-t", f"={session}:", "#{pane_pid}|#{pane_current_path}")
    pid, _, cwd = result.stdout.strip().partition("|")
    return (int(pid) if result.returncode == 0 and pid.isdigit() else 0), cwd


def descendants(root_pid):
    children = {}
    for entry in os.scandir("/proc"):
        if not entry.name.isdigit():
            continue
        try:
            with open(f"/proc/{entry.name}/stat", "rb") as fh:
                fields = fh.read().rsplit(b")", 1)[1].split()
        except (OSError, IndexError):
            continue
        children.setdefault(int(fields[1]), []).append(int(entry.name))
    out, todo = [], [root_pid]
    while todo:
        pid = todo.pop()
        out.append(pid)
        todo.extend(children.get(pid, ()))
    return out


def open_conversations(pids, home):
    """Conversation ids whose presence lock or database a process in pids holds open."""
    presence, conversations = str(home / "presence") + "/", str(home / "conversations") + "/"
    found = set()
    for pid in pids:
        try:
            fds = os.listdir(f"/proc/{pid}/fd")
        except OSError:
            continue
        for fd in fds:
            try:
                target = os.readlink(f"/proc/{pid}/fd/{fd}")
            except OSError:
                continue
            for prefix in (presence, conversations):
                if target.startswith(prefix):
                    match = CONV_RE.match(target[len(prefix):])
                    if match:
                        found.add(match.group(0))
    return found


def transcript_path(conv):
    logs = agy_home() / "brain" / conv / ".system_generated" / "logs"
    full = logs / "transcript_full.jsonl"
    return full if full.is_file() else logs / "transcript.jsonl"


def _claude_expected_log_path(sid, cwd, home):
    if not cwd:
        return None
    slug = re.sub(r"[^a-zA-Z0-9-]", "-", cwd)
    return home / "projects" / slug / f"{sid}.jsonl"


def _claude_log_for_session(sid, cwd, home):
    projects = home / "projects"
    if not projects.is_dir():
        return None
    direct = _claude_expected_log_path(sid, cwd, home)
    if direct and direct.is_file():
        return direct
    for match in projects.glob(f"*/{sid}.jsonl"):
        if match.is_file():
            return match
    return None


def _bind_claude(pids, cwd):
    home = claude_home()
    sessions_dir = home / "sessions"
    found = []
    pending = []
    for pid in pids:
        meta = sessions_dir / f"{pid}.json"
        if not meta.is_file():
            continue
        try:
            data = json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        sid = data.get("sessionId")
        if isinstance(sid, str) and CONV_RE.fullmatch(sid):
            eff_cwd = data.get("cwd") or cwd
            path = _claude_log_for_session(sid, eff_cwd, home)
            if path:
                found.append((sid, path))
            else:
                expected = _claude_expected_log_path(sid, eff_cwd, home)
                if expected:
                    pending.append((sid, expected, meta.stat().st_mtime))
    if not found:
        projects_prefix = str(home / "projects") + "/"
        for pid in pids:
            try:
                fds = os.listdir(f"/proc/{pid}/fd")
            except OSError:
                continue
            for fd in fds:
                try:
                    target = os.readlink(f"/proc/{pid}/fd/{fd}")
                except OSError:
                    continue
                if target.startswith(projects_prefix) and target.endswith(".jsonl"):
                    match = CONV_RE.search(Path(target).stem)
                    if match and Path(target).is_file():
                        found.append((match.group(0), Path(target)))
    if found:
        sid, path = max(found, key=lambda item: item[1].stat().st_mtime)
        return {"cli": "claude", "conv": sid, "path": path}
    if pending:
        sid, expected, _ = max(pending, key=lambda item: item[2])
        return {"cli": "claude", "conv": sid, "path": expected}
    return None


def _bind_codex(pids, cwd):
    home = codex_home()
    sessions_dir = home / "sessions"
    if not sessions_dir.is_dir():
        return None
    prefix = str(sessions_dir) + "/"
    found = []
    for pid in pids:
        try:
            fds = os.listdir(f"/proc/{pid}/fd")
        except OSError:
            continue
        for fd in fds:
            try:
                target = os.readlink(f"/proc/{pid}/fd/{fd}")
            except OSError:
                continue
            if target.startswith(prefix) and target.endswith(".jsonl") and Path(target).is_file():
                match = CONV_RE.search(Path(target).stem)
                if match:
                    found.append((match.group(0), Path(target)))
    if found:
        tid, path = max(found, key=lambda item: item[1].stat().st_mtime)
        return {"cli": "codex", "conv": tid, "path": path}
    return None


_AGY_BIND_CACHE: dict[str, tuple[int, str, Path, float, float]] = {}
_AGY_BIND_CACHE_TTL = 60.0


def _subagent_conversations(convs, home):
    """Return the subset of convs that are subagent conversations."""
    conv_list = [c for c in convs if c]
    if not conv_list:
        return set()
    subagents = set()
    known_in_db = set()
    db_path = home / "conversation_summaries.db"
    if db_path.is_file():
        conn = None
        try:
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=0.5)
            placeholders = ",".join("?" for _ in conv_list)
            for row in conn.execute(
                f"SELECT conversation_id, parent_conversation_id, nesting_depth "
                f"FROM conversation_summaries WHERE conversation_id IN ({placeholders})",
                conv_list,
            ):
                cid, parent_id, depth = row[0], row[1], row[2]
                known_in_db.add(cid)
                if (isinstance(parent_id, str) and parent_id.strip()) or (isinstance(depth, int) and depth > 0):
                    subagents.add(cid)
            try:
                for row in conn.execute(
                    f"SELECT conversation_id, parent_id "
                    f"FROM conversation_parents WHERE conversation_id IN ({placeholders})",
                    conv_list,
                ):
                    cid, parent_id = row[0], row[1]
                    known_in_db.add(cid)
                    if isinstance(parent_id, str) and parent_id.strip():
                        subagents.add(cid)
            except sqlite3.OperationalError:
                pass
        except (sqlite3.Error, OSError):
            pass
        finally:
            if conn is not None:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass
    for cid in conv_list:
        if cid in known_in_db or cid in subagents:
            continue
        tpath = transcript_path(cid)
        if not tpath.is_file():
            continue
        try:
            with tpath.open("r", encoding="utf-8", errors="replace") as fh:
                first_line = fh.readline().strip()
            if not first_line:
                continue
            step = json.loads(first_line)
            if isinstance(step, dict) and step.get("type") == "SYSTEM_MESSAGE":
                subagents.add(cid)
        except (OSError, ValueError):
            pass
    return subagents


def bind_info(session, *, pid=None, cwd=None):
    """The CLI conversation/session this room is in right now, or None."""
    sess = hooks.read_session(session)
    if sess:
        cli = sess.get("cli") or "claude"
        tpath = sess.get("transcript_path") or ""
        if tpath:
            p = Path(tpath)
            conv = sess.get("session_id") or p.stem
            return {"cli": cli, "conv": conv, "path": p}
        sid = sess.get("session_id") or ""
        if sid and cli == "claude":
            if pid is None:
                pid, cwd = pane_facts(session)
            expected = _claude_expected_log_path(sid, cwd, claude_home())
            if expected:
                return {"cli": "claude", "conv": sid, "path": expected}
    if pid is None:
        pid, cwd = pane_facts(session)
    if not pid:
        return None
    now = time.time()
    home = agy_home()
    cached = _AGY_BIND_CACHE.get(session)
    if cached:
        c_pid, c_conv, c_path, c_mtime, c_at = cached
        if (
            c_pid == pid
            and now - c_at < _AGY_BIND_CACHE_TTL
            and os.path.exists(f"/proc/{pid}")
            and c_conv not in _subagent_conversations([c_conv], home)
        ):
            try:
                if c_path.is_file() and c_path.stat().st_mtime >= c_mtime:
                    return {"cli": "agy", "conv": c_conv, "path": c_path}
            except OSError:
                pass
        _AGY_BIND_CACHE.pop(session, None)
    pids = descendants(pid)
    open_convs = open_conversations(pids, home)
    if open_convs:
        subagents = _subagent_conversations(open_convs, home)
        primary_convs = [c for c in open_convs if c not in subagents]
        candidates = primary_convs if primary_convs else list(open_convs)
        existing_convs = [c for c in candidates if transcript_path(c).is_file()]
        if existing_convs:
            conv = max(existing_convs, key=lambda c: transcript_path(c).stat().st_mtime)
            tpath = transcript_path(conv)
            if os.path.exists(f"/proc/{pid}"):
                try:
                    _AGY_BIND_CACHE[session] = (pid, conv, tpath, tpath.stat().st_mtime, now)
                except OSError:
                    pass
            return {"cli": "agy", "conv": conv, "path": tpath}
        conv = sorted(candidates)[0]
        return {"cli": "agy", "conv": conv, "path": transcript_path(conv)}
    return _bind_claude(pids, cwd) or _bind_codex(pids, cwd)


def bind(session):
    """The conversation/session id this room is in right now, or None."""
    info = bind_info(session)
    return info["conv"] if info else None


def parse_event_id(value):
    match = EVENT_ID_RE.fullmatch((value or "").strip())
    return (match.group(1), int(match.group(2))) if match else None


PARSERS = {"agy": agy.Parser, "claude": claude.Parser, "codex": codex.Parser}


class Tail:
    """Incremental reader of one transcript; keeps the parser state so results find their tool calls."""

    def __init__(self, conv, cli="agy", path=None):
        self.conv = conv
        self.cli = cli if cli in PARSERS else "agy"
        self.path = Path(path) if path else transcript_path(conv)
        self.parser = PARSERS[self.cli]()
        self.offset = 0
        self.last_assistant_text = ""
        self.backlog = deque(maxlen=BACKLOG)

    def clone(self):
        dup = Tail(self.conv, cli=self.cli, path=self.path)
        dup.parser = copy.deepcopy(self.parser)
        dup.offset = self.offset
        dup.last_assistant_text = self.last_assistant_text
        dup.backlog = deque(self.backlog, maxlen=BACKLOG)
        return dup

    @property
    def open_turn(self):
        return bool(self.parser.open_turn)

    @property
    def pending_action(self):
        act = self.parser.pending_action
        if not act:
            return None
        if act.get("detail") or not self.last_assistant_text:
            return act
        return {**act, "detail": self.last_assistant_text}

    @property
    def model(self):
        return getattr(self.parser, "model", "") or ""

    @property
    def effort(self):
        return getattr(self.parser, "effort", "") or ""

    @property
    def permission_mode(self):
        return getattr(self.parser, "permission_mode", "") or ""

    @property
    def picker_seq(self):
        return int(getattr(self.parser, "picker_seq", 0) or 0)

    @property
    def context_usage(self):
        return getattr(self.parser, "context_usage", None)

    def read(self, since=0):
        """Events from complete lines past the current offset; only lines ending after `since` are returned."""
        try:
            size = self.path.stat().st_size
        except FileNotFoundError:
            # Allow matched-empty binding before the CLI creates its transcript on disk.
            return [] if self.offset == 0 else None
        except OSError:
            return None
        if size < self.offset:
            return None
        if size == self.offset:
            return []
        with open(self.path, "rb") as fh:
            fh.seek(self.offset)
            data = fh.read(size - self.offset)
        end = data.rfind(b"\n")
        if end < 0:
            return []
        events, pos = [], self.offset
        for line in data[:end + 1].splitlines(keepends=True):
            pos += len(line)
            try:
                record = json.loads(line)
            except ValueError:
                continue
            parsed = self.parser.feed(record)
            for ev in parsed:
                if ev.get("kind") == "assistant" and isinstance(ev.get("text"), str) and ev["text"].strip():
                    self.last_assistant_text = ev["text"].strip()
            self.backlog.extend(parsed)
            if pos > since:
                events.extend(parsed)
        self.offset = pos
        return events

    def event_id(self):
        return f"{self.conv}:{self.offset}"


_STATUS_CACHE = {}
_TAIL_LOCK = threading.Lock()


def get_cached_tail(conv, cli="agy", path=None):
    """Return an isolated Tail snapshot and its recent backlog without re-parsing from byte 0."""
    target_path = Path(path) if path else transcript_path(conv)
    cache_key = str(target_path)
    with _TAIL_LOCK:
        cached = _STATUS_CACHE.get(cache_key)
        tail = cached["tail"] if cached and cached["conv"] == conv else None
        if tail is None:
            tail = Tail(conv, cli=cli, path=target_path)
        events = tail.read()
        if events is None:
            tail = Tail(conv, cli=cli, path=target_path)
            events = tail.read()
        if events is None:
            return None, []
        try:
            st = target_path.stat()
            status = {
                "bound": True,
                "cli": cli,
                "conv": conv,
                "open_turn": tail.open_turn,
                "pending_action": tail.pending_action,
                "log_mtime": st.st_mtime,
                "model": tail.model,
                "effort": tail.effort,
                "permission_mode": tail.permission_mode,
                "picker_seq": tail.picker_seq,
                "context_usage": tail.context_usage,
            }
            _STATUS_CACHE[cache_key] = {"size": st.st_size, "mtime_ns": st.st_mtime_ns, "conv": conv, "tail": tail, "status": status}
            if len(_STATUS_CACHE) > 64:
                _STATUS_CACHE.pop(next(iter(_STATUS_CACHE)))
        except OSError:
            pass
        return tail.clone(), list(tail.backlog)[-BACKLOG:]


def room_status(session, *, pid=None, cwd=None):
    """Return log-derived status for a room without screen scraping."""
    info = bind_info(session, pid=pid, cwd=cwd)
    empty = {
        "bound": False, "cli": None, "conv": None, "open_turn": False, "pending_action": None,
        "log_mtime": None, "model": "", "effort": "", "permission_mode": "", "picker_seq": 0, "context_usage": None,
    }
    if not info:
        return empty
    path = info["path"]
    try:
        st = path.stat()
    except FileNotFoundError:
        return dict(empty, bound=True, cli=info["cli"], conv=info["conv"])
    except OSError:
        return dict(empty, cli=info["cli"], conv=info["conv"])
    cache_key = str(path)
    with _TAIL_LOCK:
        cached = _STATUS_CACHE.get(cache_key)
        if cached and cached["size"] == st.st_size and cached["mtime_ns"] == st.st_mtime_ns:
            return dict(cached["status"])
        tail = cached["tail"] if cached and cached["size"] <= st.st_size and cached["conv"] == info["conv"] else Tail(info["conv"], cli=info["cli"], path=path)
        if tail.read() is None:
            tail = Tail(info["conv"], cli=info["cli"], path=path)
            tail.read()
        status = {
            "bound": True,
            "cli": info["cli"],
            "conv": info["conv"],
            "open_turn": tail.open_turn,
            "pending_action": tail.pending_action,
            "log_mtime": st.st_mtime,
            "model": tail.model,
            "effort": tail.effort,
            "permission_mode": tail.permission_mode,
            "picker_seq": tail.picker_seq,
            "context_usage": tail.context_usage,
        }
        _STATUS_CACHE[cache_key] = {"size": st.st_size, "mtime_ns": st.st_mtime_ns, "conv": info["conv"], "tail": tail, "status": status}
        if len(_STATUS_CACHE) > 64:
            _STATUS_CACHE.pop(next(iter(_STATUS_CACHE)))
        return dict(status)


def image_kind(head):
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return next((ext for magic, ext in IMAGE_TYPES if head.startswith(magic)), None)


def _real(path):
    try:
        return Path(os.path.realpath(path, strict=True))
    except (OSError, ValueError):
        return None


def image_roots(session, conv=None):
    home = _real(Path.home())
    roots = []
    _, cwd = pane_facts(session)
    work = _real(cwd) if cwd else None
    # A room started in $HOME (or above) would open the whole home folder; only a narrower folder counts.
    if work and home and work != home and home not in work.parents and work not in home.parents and work != Path("/"):
        roots.append(work)
    for candidate in (workspace() / "scratch", workspace() / "cases", room.state_dir() / "drops"):
        real = _real(candidate)
        if real:
            roots.append(real)
    if conv and CONV_RE.fullmatch(conv):
        real = _real(agy_home() / "brain" / conv)
        if real:
            roots.append(real)
    return roots


def _resolve_allowed_path(session, raw, conv, allowed_exts, bad_ext_msg):
    """Validate and resolve a local file path inside the room's allowed roots."""
    if not isinstance(raw, str) or not raw or len(raw) > PATH_MAX or "\x00" in raw:
        raise ImageRefused("bad path", 400)
    path = os.path.expanduser(raw) if raw.startswith("~/") else raw
    if not os.path.isabs(path):
        raise ImageRefused("absolute path required", 400)
    if Path(path).suffix.lower() not in allowed_exts:
        raise ImageRefused(bad_ext_msg)
    real = _real(path)
    if real is None:
        raise ImageRefused("not found", 404)
    root = next((r for r in image_roots(session, conv) if real == r or r in real.parents), None)
    if root is None:
        raise ImageRefused("outside allowed folders")
    for part in real.relative_to(root).parts:
        if (part.startswith(".") and part not in OPEN_DOT_DIRS) or SECRET_PARTS.match(part):
            raise ImageRefused("hidden or secret folder")
    if real.suffix.lower() not in allowed_exts:
        raise ImageRefused(bad_ext_msg)
    return real


def resolve_image(session, raw, conv=None):
    """Real path and kind of an image the room may show, or ImageRefused."""
    return _resolve_allowed_path(session, raw, conv, IMAGE_EXTS, "not an image path")


def resolve_doc(session, raw, conv=None):
    """Real path of a Markdown/HTML file the room may view read-only, or ImageRefused."""
    return _resolve_allowed_path(session, raw, conv, DOC_EXTS, "not a markdown or html file")


_OPEN_FILE_SECRET_PARTS = re.compile(r"^(secrets?|credentials.*|\.env.*|\.ssh|id_[a-z0-9_]+)$", re.I)
_OPEN_FILE_SECRET_SUFFIXES = {".pem", ".key"}


def _open_file_allowed_roots():
    ws = _real(workspace())
    roots = [ws] if ws else []
    home = _real(Path.home())
    if home and home not in roots:
        roots.append(home)
    users_dir = Path("/mnt/c/Users")
    if users_dir.is_dir():
        try:
            for entry in users_dir.iterdir():
                dl = _real(entry / "Downloads")
                if dl and dl.is_dir():
                    roots.append(dl)
        except OSError:
            pass
    g_root = _real("/mnt/g")
    if g_root and g_root.exists():
        roots.append(g_root)
    return roots


def _open_file_denied_prefixes():
    home = Path.home()
    prefixes = []
    for rel in (
        home / ".ssh",
        home / ".gnupg",
        home / ".aws",
        home / ".config" / "gh",
    ):
        resolved = _real(rel)
        prefixes.append(resolved if resolved else rel.resolve(strict=False))
    return prefixes


def resolve_open_file_url(raw):
    """Validate a file:/// URL or local path against strict secret & root rules."""
    if not isinstance(raw, str) or not raw or len(raw) > PATH_MAX or "\x00" in raw:
        raise ImageRefused("bad path", 400)
    text = raw.strip()
    if text.startswith("file://"):
        from urllib.parse import unquote, urlsplit
        parsed = urlsplit(text)
        if parsed.scheme != "file" or parsed.netloc not in ("", "localhost"):
            raise ImageRefused("bad file url", 400)
        text = unquote(parsed.path)
        if re.match(r"^/[A-Za-z]:/", text):
            drive = text[1].lower()
            text = f"/mnt/{drive}{text[3:]}"
    elif text.startswith("~/"):
        text = os.path.expanduser(text)
    if not text.startswith("/"):
        raise ImageRefused("absolute path required", 400)
    parts = [p for p in text.split("/") if p]
    if ".." in parts:
        raise ImageRefused("path traversal rejected", 403)
    for part in parts:
        if _OPEN_FILE_SECRET_PARTS.match(part):
            raise ImageRefused("secret path denied", 403)
    if Path(text).suffix.lower() in _OPEN_FILE_SECRET_SUFFIXES:
        raise ImageRefused("secret key file denied", 403)
    try:
        real = Path(text).resolve(strict=True)
    except OSError as exc:
        raise ImageRefused("not found", 404) from exc
    for prefix in _open_file_denied_prefixes():
        if real == prefix or prefix in real.parents:
            raise ImageRefused("secret path denied", 403)
    for part in real.parts:
        if _OPEN_FILE_SECRET_PARTS.match(part):
            raise ImageRefused("secret path denied", 403)
    if real.suffix.lower() in _OPEN_FILE_SECRET_SUFFIXES:
        raise ImageRefused("secret key file denied", 403)
    roots = _open_file_allowed_roots()
    if not any(real == r or r in real.parents for r in roots):
        raise ImageRefused("outside allowed folders", 403)
    return real


def read_doc(real):
    """Read a validated Markdown/HTML file without following swapped symlinks."""
    try:
        fd = os.open(real, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0))
    except OSError as exc:
        raise ImageRefused("cannot open", 404) from exc
    with os.fdopen(fd, "rb") as fh:
        info = os.fstat(fh.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ImageRefused("not a regular file")
        if info.st_size > DOC_MAX:
            raise ImageRefused("file too large", 413)
        data = fh.read(DOC_MAX + 1)
    if len(data) > DOC_MAX:
        raise ImageRefused("file too large", 413)
    return data.decode("utf-8", errors="replace")


class _ViewerHTMLSanitizer(HTMLParser):
    """Parser-based HTML sanitizer that strips dangerous tags, event handlers, and unsafe URIs."""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.out = []
        self._skip_depth = 0
        self._in_style = False

    @staticmethod
    def _clean_css(css_text):
        cleaned = _CSS_IMPORT_RE.sub("", css_text or "")
        return _CSS_DANGEROUS_RE.sub("/* blocked */", cleaned)

    @staticmethod
    def _is_unsafe_uri(val, *, block_external=False):
        norm = re.sub(r"[\s\x00-\x1f]+", "", val or "").lower()
        if norm.startswith(("javascript:", "vbscript:", "data:text/html")):
            return True
        if block_external and norm.startswith(("http:", "https:", "//")):
            return True
        return False

    def handle_starttag(self, tag, attrs):
        t = tag.lower()
        if self._skip_depth:
            if t in _DROP_WITH_BODY_TAGS:
                self._skip_depth += 1
            return
        if t in _DROP_WITH_BODY_TAGS:
            self._skip_depth = 1
            return
        if t in _DROP_VOID_TAGS:
            return
        safe_attrs = []
        for k, v in attrs:
            name = (k or "").lower()
            if not name or name.startswith("on") or name == "srcdoc":
                continue
            val = "" if v is None else str(v)
            if name in _URL_ATTRS:
                block_ext = t in _EXT_SRC_TAGS and name in ("src", "href")
                if self._is_unsafe_uri(val, block_external=block_ext):
                    if block_ext:
                        self.out.append("<!-- external resource blocked -->")
                        return
                    val = "#blocked"
            elif name == "style":
                val = self._clean_css(val)
            safe_attrs.append(f'{name}="{_html_escape(val, quote=True)}"')
        attr_str = (" " + " ".join(safe_attrs)) if safe_attrs else ""
        self.out.append(f"<{t}{attr_str}>")
        if t == "style":
            self._in_style = True

    def handle_startendtag(self, tag, attrs):
        t = tag.lower()
        if self._skip_depth or t in _DROP_WITH_BODY_TAGS or t in _DROP_VOID_TAGS:
            return
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        t = tag.lower()
        if self._skip_depth:
            if t in _DROP_WITH_BODY_TAGS:
                self._skip_depth -= 1
            return
        if t in _DROP_VOID_TAGS or t in _VOID_HTML_TAGS:
            return
        if t == "style":
            self._in_style = False
        self.out.append(f"</{t}>")

    def handle_data(self, data):
        if self._skip_depth:
            return
        if self._in_style:
            self.out.append(self._clean_css(data))
        else:
            self.out.append(_html_escape(data, quote=False))

    def handle_entityref(self, name):
        if not self._skip_depth:
            self.out.append(f"&{name};")

    def handle_charref(self, name):
        if not self._skip_depth:
            self.out.append(f"&#{name};")

    def handle_comment(self, data):
        pass


def sanitize_viewer_html(raw_html):
    """Strip scripts, forms, inline handlers, javascript URIs, and external resources using HTMLParser."""
    parser = _ViewerHTMLSanitizer()
    parser.feed(raw_html or "")
    parser.close()
    return "".join(parser.out)


def read_image(real):
    """(bytes, content type) of an allowed image; the file is opened without following a swapped-in link."""
    try:
        fd = os.open(real, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0))
    except OSError as exc:
        raise ImageRefused("cannot open", 404) from exc
    with os.fdopen(fd, "rb") as fh:
        info = os.fstat(fh.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ImageRefused("not a regular file")
        if info.st_size > IMAGE_MAX:
            raise ImageRefused("image too large", 413)
        data = fh.read(IMAGE_MAX + 1)
    if len(data) > IMAGE_MAX:
        raise ImageRefused("image too large", 413)
    kind = image_kind(data[:12])
    if not kind:
        raise ImageRefused("not a PNG, JPEG, GIF or WebP image", 415)
    return data, CONTENT_TYPES[kind]


def with_image_urls(session, conv, events):
    """Keeps image events the room may show (as a deck URL); drops the rest."""
    from urllib.parse import quote
    out = []
    for event in events:
        if event.get("kind") != "image":
            out.append(event)
            continue
        try:
            real = resolve_image(session, event["path"], conv)
        except ImageRefused:
            continue
        out.append(dict(event, name=real.name, src=f"api/chat/image?room={quote(session)}&path={quote(event['path'], safe='')}"))
    return out


_SYNTHETIC_EVENTS = {}
_SYNTHETIC_LOCK = threading.Lock()
_AGY_RULE_RE = re.compile(r"^[─━\-]{4,}$")
_BANG_SAFE_RE = re.compile(r"[^A-Za-z0-9_.-]+")
BANG_OUTPUT_MAX = 8192
BANG_SIDECAR_MAX = 400


def _bang_log_path(session, conv=None):
    key = conv if isinstance(conv, str) and conv.strip() else f"room-{session}"
    safe = _BANG_SAFE_RE.sub("_", key.strip())[:120] or "default"
    return room.state_dir() / "bang-logs" / f"{safe}.jsonl"


def _load_bang_log(path):
    records = []
    if not path.is_file():
        return records
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return records
    for idx, raw in enumerate(lines, start=1):
        raw = raw.strip()
        if not raw:
            continue
        try:
            obj = json.loads(raw)
        except ValueError:
            continue
        if isinstance(obj, dict) and isinstance(obj.get("event"), dict):
            seq = obj.get("seq")
            records.append((int(seq) if isinstance(seq, int) else idx, dict(obj["event"])))
    return records


def push_synthetic_event(session, event, *, conv=None):
    """Persist and buffer a synthetic chat event (e.g., agy local !shell output) and return its sequence id."""
    path = _bang_log_path(session, conv=conv)
    with _SYNTHETIC_LOCK:
        records = _load_bang_log(path)
        seq = (records[-1][0] + 1) if records else 1
        ev = dict(event)
        records.append((seq, ev))
        if len(records) > BANG_SIDECAR_MAX:
            records = records[-BANG_SIDECAR_MAX:]
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"seq": seq, "event": ev}, ensure_ascii=False) + "\n")
        except OSError:
            pass
        _SYNTHETIC_EVENTS[str(path)] = deque(records, maxlen=BANG_SIDECAR_MAX)
        return seq


def read_synthetic_events(session, since=0, *, conv=None):
    """Return persisted synthetic events for `session`/`conv` with seq > `since`, plus latest seq."""
    path = _bang_log_path(session, conv=conv)
    with _SYNTHETIC_LOCK:
        records = _load_bang_log(path)
        if not records:
            cached = _SYNTHETIC_EVENTS.get(str(path))
            records = list(cached) if cached else []
        else:
            _SYNTHETIC_EVENTS[str(path)] = deque(records, maxlen=BANG_SIDECAR_MAX)
        if not records:
            return [], since
        events = [dict(ev) for seq, ev in records if seq > since]
        latest = records[-1][0]
        return events, max(since, latest)


def merge_events_chronologically(base_events, syn_events):
    """Merge transcript events with persisted synthetic events in chronological order."""
    if not syn_events:
        return list(base_events)
    if not base_events:
        return list(syn_events)
    from .chatlog import parse_iso_timestamp
    tagged = []
    last_ts = 0.0
    for idx, ev in enumerate(base_events):
        ts = parse_iso_timestamp(ev.get("at"))
        if ts is None:
            ts = last_ts
        else:
            last_ts = ts
        tagged.append((ts, 0, idx, ev))
    for idx, ev in enumerate(syn_events):
        ts = parse_iso_timestamp(ev.get("at"))
        if ts is None:
            ts = last_ts
        tagged.append((ts, 1, idx, ev))
    tagged.sort(key=lambda item: (item[0], item[1], item[2]))
    return [item[3] for item in tagged]


def extract_agy_bang_result(pane_text, cmd):
    """Extract (done, output, truncated) for the most recent `● ! <cmd>` block in an agy pane."""
    lines = (pane_text or "").splitlines()
    cmd_norm = " ".join((cmd or "").strip().split())
    match_end = -1
    for i in range(len(lines) - 1, -1, -1):
        stripped = lines[i].strip()
        if not stripped.startswith("● !"):
            continue
        cmd_parts = [stripped[3:].strip()]
        j = i + 1
        while j < len(lines):
            nxt = lines[j].strip()
            if (
                not nxt
                or nxt.startswith("⎿")
                or nxt.startswith("● ")
                or _AGY_RULE_RE.match(nxt)
                or nxt in (">", "❯", "›")
                or nxt.startswith(("> ", "❯ ", "› "))
            ):
                break
            cmd_parts.append(nxt)
            j += 1
        body = " ".join(" ".join(cmd_parts).split())
        if not cmd_norm or body == cmd_norm:
            match_end = j
            break
    if match_end < 0:
        return False, "", False
    out_lines = []
    done = False
    for line in lines[match_end:]:
        s = line.strip()
        if (
            _AGY_RULE_RE.match(s)
            or s in (">", "❯", "›")
            or s.startswith(("> ", "❯ ", "› ", "● "))
        ):
            done = True
            break
        if s.startswith("⎿"):
            out_lines.append(s[1:].lstrip())
        elif out_lines:
            out_lines.append("" if not s else line.rstrip())
    text = "\n".join(out_lines).strip("\n")
    if len(text) > BANG_OUTPUT_MAX:
        return done, text[:BANG_OUTPUT_MAX] + "\n…(truncated)", True
    return done, text, False


def extract_agy_bang_output(pane_text, cmd):
    """Extract (done, output) for the most recent `● ! <cmd>` block in an agy pane."""
    done, text, _ = extract_agy_bang_result(pane_text, cmd)
    return done, text
