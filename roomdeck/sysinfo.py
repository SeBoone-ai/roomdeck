"""OS-specific process, open-file, system metric, and file-opener helpers."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time

PROC_ROOT = Path("/proc")
_OPEN_FILES_TTL = 2.0
_OPEN_FILES_CACHE_MAX = 64
_open_files_lock = threading.Lock()
_open_files_cache: dict[tuple[int, ...], tuple[float, tuple[str, ...]]] = {}

# Launchable macOS bundles/installers reveal in Finder instead of executing.
MACOS_REVEAL_EXTS = frozenset({
    ".app",
    ".command",
    ".tool",
    ".terminal",
    ".workflow",
    ".pkg",
    ".mpkg",
    ".dmg",
    ".action",
    ".scpt",
    ".scptd",
    ".prefpane",
    ".saver",
    ".kext",
    ".plugin",
})

_VM_PAGE_SIZE_RE = re.compile(r"page size of (\d+) bytes")
_VM_STAT_LINE_RE = re.compile(r'^"?([^":]+)"?\s*:\s*(\d+)\.?$')
_cpu_sample = {"stat": None}


def has_proc():
    return PROC_ROOT.is_dir()


def _parse_ps_ppid_map(output):
    children: dict[int, list[int]] = {}
    for line in output.splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        try:
            pid = int(parts[0])
            ppid = int(parts[1])
        except ValueError:
            continue
        children.setdefault(ppid, []).append(pid)
    return children


def _proc_children_map():
    children: dict[int, list[int]] = {}
    for entry in os.scandir(PROC_ROOT):
        if not entry.name.isdigit():
            continue
        try:
            with open(f"{PROC_ROOT}/{entry.name}/stat", "rb") as fh:
                fields = fh.read().rsplit(b")", 1)[1].split()
            children.setdefault(int(fields[1]), []).append(int(entry.name))
        except (OSError, IndexError, ValueError):
            continue
    return children


def _ps_children_map():
    try:
        res = subprocess.run(
            ["ps", "-axo", "pid=,ppid="],
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return {}
    if res.returncode != 0 and not res.stdout:
        return {}
    return _parse_ps_ppid_map(res.stdout)


def descendants(root_pid):
    """Return root_pid and all descendant PIDs."""
    try:
        children = _proc_children_map() if has_proc() else _ps_children_map()
    except OSError:
        children = _ps_children_map()
    out, todo, seen = [], [root_pid], {root_pid}
    while todo:
        pid = todo.pop()
        out.append(pid)
        for child in children.get(pid, ()):
            if child not in seen:
                seen.add(child)
                todo.append(child)
    return out


def _parse_lsof_paths(output):
    paths = []
    seen = set()
    for line in output.splitlines():
        if not line.startswith("n/"):
            continue
        path = line[1:]
        if path not in seen:
            seen.add(path)
            paths.append(path)
    return tuple(paths)


def _proc_open_files(pids):
    paths = []
    seen = set()
    for pid in pids:
        fd_dir = f"{PROC_ROOT}/{pid}/fd"
        try:
            fds = os.listdir(fd_dir)
        except OSError:
            continue
        for fd in fds:
            try:
                target = os.readlink(f"{fd_dir}/{fd}")
            except OSError:
                continue
            if target not in seen:
                seen.add(target)
                paths.append(target)
    return tuple(paths)


def _lsof_open_files(key):
    now = time.monotonic()
    with _open_files_lock:
        cached = _open_files_cache.get(key)
        if cached and now - cached[0] < _OPEN_FILES_TTL:
            return cached[1]
    pid_arg = ",".join(str(p) for p in key)
    try:
        res = subprocess.run(
            ["lsof", "-n", "-P", "-Fn", "-p", pid_arg],
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
        paths = _parse_lsof_paths(res.stdout or "")
    except (OSError, subprocess.SubprocessError):
        paths = ()
    with _open_files_lock:
        if len(_open_files_cache) >= _OPEN_FILES_CACHE_MAX:
            expired = [k for k, (ts, _) in _open_files_cache.items() if now - ts >= _OPEN_FILES_TTL]
            for k in expired:
                _open_files_cache.pop(k, None)
            if len(_open_files_cache) >= _OPEN_FILES_CACHE_MAX:
                oldest = min(_open_files_cache, key=lambda k: _open_files_cache[k][0])
                _open_files_cache.pop(oldest, None)
        _open_files_cache[key] = (now, paths)
    return paths


def clear_open_files_cache():
    with _open_files_lock:
        _open_files_cache.clear()


def open_files(pids):
    """Return absolute file paths currently held open by processes in pids."""
    key = tuple(sorted({int(p) for p in pids if isinstance(p, int) and p > 0}))
    if not key:
        return ()
    if has_proc():
        return _proc_open_files(key)
    return _lsof_open_files(key)


def pid_alive(pid):
    """Return True if process pid currently exists."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except ProcessLookupError:
        return False
    except OSError:
        return False


def _run_text(cmd, timeout=2.0):
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0:
        return None
    return res.stdout


def _cpu_percent_proc():
    fields = [int(v) for v in (PROC_ROOT / "stat").read_text().split("\n", 1)[0].split()[1:]]
    idle, total = fields[3] + fields[4], sum(fields)
    last, _cpu_sample["stat"] = _cpu_sample["stat"], (idle, total)
    if not last or total == last[1]:
        return None
    return round(100 * (1 - (idle - last[0]) / (total - last[1])))


def _cpu_percent_darwin():
    ncpu_raw = _run_text(["sysctl", "-n", "hw.ncpu"])
    ps_raw = _run_text(["ps", "-A", "-o", "%cpu="])
    if not ncpu_raw or ps_raw is None:
        return None
    ncpu = int(ncpu_raw.strip())
    if ncpu <= 0:
        return None
    total_pct = 0.0
    for line in ps_raw.splitlines():
        token = line.strip()
        if not token:
            continue
        try:
            total_pct += float(token)
        except ValueError:
            continue
    return max(0, min(100, round(total_pct / ncpu)))


def cpu_percent():
    if (PROC_ROOT / "stat").is_file():
        return _cpu_percent_proc()
    if sys.platform == "darwin":
        return _cpu_percent_darwin()
    return None


def _memory_percent_proc():
    info = dict(line.split(":", 1) for line in (PROC_ROOT / "meminfo").read_text().splitlines() if ":" in line)
    total, available = int(info["MemTotal"].split()[0]), int(info["MemAvailable"].split()[0])
    return round(100 * (1 - available / total))


def _parse_vm_stat_used_bytes(output):
    page_size = None
    pages: dict[str, int] = {}
    for line in output.splitlines():
        if page_size is None:
            match = _VM_PAGE_SIZE_RE.search(line)
            if match:
                page_size = int(match.group(1))
                continue
        match = _VM_STAT_LINE_RE.match(line.strip())
        if match:
            pages[match.group(1)] = int(match.group(2))
    if not page_size or not pages:
        return None
    used_pages = (
        pages.get("Pages active", 0)
        + pages.get("Pages wired down", 0)
        + pages.get("Pages occupied by compressor", 0)
    )
    return used_pages * page_size


def _memory_percent_darwin():
    memsize_raw = _run_text(["sysctl", "-n", "hw.memsize"])
    vm_raw = _run_text(["vm_stat"])
    if not memsize_raw or not vm_raw:
        return None
    total = int(memsize_raw.strip())
    if total <= 0:
        return None
    used = _parse_vm_stat_used_bytes(vm_raw)
    if used is None:
        return None
    return max(0, min(100, round(100 * used / total)))


def memory_percent():
    if (PROC_ROOT / "meminfo").is_file():
        return _memory_percent_proc()
    if sys.platform == "darwin":
        return _memory_percent_darwin()
    return None


def open_file_command(path):
    """Build the OS command to open or safely reveal path, or None if unavailable."""
    target = Path(path)
    if sys.platform == "darwin":
        opener = "/usr/bin/open" if os.path.isfile("/usr/bin/open") else shutil.which("open")
        if not opener:
            return None
        if target.suffix.lower() in MACOS_REVEAL_EXTS:
            return [opener, "-R", str(target)]
        return [opener, str(target)]
    opener = shutil.which("wslview") or shutil.which("xdg-open")
    if not opener:
        return None
    return [opener, str(target)]
