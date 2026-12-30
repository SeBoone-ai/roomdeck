"""PR 2 tests: role cards, SessionStart hook context, install completeness, and home immutability."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import install
from roomdeck import hooks, room

LEAD_LINE = "This card describes how this RoomDeck room works. Instructions from the user and the project take priority."
ROLE_NAMES = ("talk", "conductor", "project", "worker")


def _tree_hashes(root: Path) -> dict[str, str]:
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            out[p.relative_to(root).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def test_role_cards_shape_limit_and_clean_paths():
    for name in ROLE_NAMES:
        path = ROOT / "roomdeck" / "roles" / f"{name}.md"
        assert path.is_file(), f"missing {path}"
        text = path.read_text(encoding="utf-8")
        assert text.startswith(LEAD_LINE), f"{name}.md missing required lead sentence"
        assert len(text) <= hooks.ROLE_CARD_LIMIT
        assert not re.search(r"/home/|/Users/|C:\\Users", text), f"host path found in {name}.md"


def test_install_files_covers_runtime_trees():
    expected = set()
    for base_name in ("roomdeck", "bin", "skills"):
        base = ROOT / base_name
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if not path.is_file():
                continue
            if "__pycache__" in path.parts or path.suffix == ".pyc":
                continue
            expected.add(path.relative_to(ROOT).as_posix())
    listed = set(install.FILES)
    missing = sorted(expected - listed)
    assert missing == [], f"Files missing from install.FILES: {missing}"


def test_hook_output_only_in_full_mode_and_records_on_failure(tmp_path, monkeypatch):
    hook_dir = tmp_path / "hooks"
    cfg = tmp_path / "config.json"
    monkeypatch.setenv("ROOMDECK_STATE", str(tmp_path / "state"))
    monkeypatch.setenv("ROOMDECK_HOOK_DIR", str(hook_dir))
    monkeypatch.setenv("ROOMDECK_CONFIG", str(cfg))
    monkeypatch.setenv("ROOMDECK_ROOM", "conductor")
    monkeypatch.setenv("ROOMDECK_ROLE", "conductor")

    hook_bin = str(ROOT / "bin" / "deck-hook")
    payload = json.dumps({"session_id": "sess-1"})

    # 1. Missing config -> no output, event still recorded.
    res = subprocess.run([hook_bin, "claude", "SessionStart"], input=payload, text=True, capture_output=True)
    assert res.returncode == 0
    assert res.stdout.strip() == ""
    assert hooks.read_session("conductor")["session_id"] == "sess-1"

    # 2. simple mode -> no output.
    cfg.write_text(json.dumps({"stack": {"mode": "simple"}}), encoding="utf-8")
    res = subprocess.run([hook_bin, "claude", "SessionStart"], input=payload, text=True, capture_output=True)
    assert res.returncode == 0
    assert res.stdout.strip() == ""

    # 3. full mode -> valid JSON with role card under limit.
    cfg.write_text(json.dumps({"stack": {"mode": "full"}}), encoding="utf-8")
    res = subprocess.run([hook_bin, "claude", "SessionStart"], input=payload, text=True, capture_output=True)
    assert res.returncode == 0
    parsed = json.loads(res.stdout)
    out = parsed["hookSpecificOutput"]
    assert out["hookEventName"] == "SessionStart"
    ctx = out["additionalContext"]
    assert ctx.startswith(LEAD_LINE)
    assert "Role: Conductor" in ctx
    assert "{{SKILL_PATH}}" not in ctx
    assert len(ctx) <= hooks.ROLE_CARD_LIMIT

    # 4. Non-SessionStart event prints nothing even in full mode.
    res = subprocess.run([hook_bin, "claude", "Stop"], input="{}", text=True, capture_output=True)
    assert res.returncode == 0
    assert res.stdout.strip() == ""

    # 5. Broken card lookup still records SessionStart and exits 0.
    monkeypatch.setenv("ROOMDECK_ROLE", "nonexistent-role-xyz")
    hooks.clear_session("conductor")
    res = subprocess.run([hook_bin, "codex", "SessionStart"], input=json.dumps({"session_id": "sess-2"}), text=True, capture_output=True)
    assert res.returncode == 0
    assert res.stdout.strip() == ""
    assert hooks.read_session("conductor")["session_id"] == "sess-2"


def test_open_room_env_agy_prompt_and_home_unchanged(tmp_path, monkeypatch):
    fake_home = tmp_path / "home"
    (fake_home / ".claude").mkdir(parents=True)
    (fake_home / ".codex").mkdir(parents=True)
    (fake_home / "CLAUDE.md").write_text("user claude\n", encoding="utf-8")
    (fake_home / "AGENTS.md").write_text("user agents\n", encoding="utf-8")
    (fake_home / "GEMINI.md").write_text("user gemini\n", encoding="utf-8")
    (fake_home / ".claude" / "settings.json").write_text("{}\n", encoding="utf-8")
    (fake_home / ".codex" / "config.toml").write_text("# user\n", encoding="utf-8")
    before = _tree_hashes(fake_home)

    cfg = tmp_path / "config.json"
    sock = str(tmp_path / "tmux.sock")
    monkeypatch.setenv("HOME", str(fake_home))
    monkeypatch.setenv("ROOMDECK_STATE", str(tmp_path / "state"))
    monkeypatch.setenv("ROOMDECK_HOOK_DIR", str(tmp_path / "hooks"))
    monkeypatch.setenv("ROOMDECK_CONFIG", str(cfg))
    monkeypatch.setenv("ROOMDECK_TMUX_SOCKET", sock)

    # Check agy args: no --prompt-interactive without full mode.
    cfg.write_text(json.dumps({"stack": {"mode": "simple"}}), encoding="utf-8")
    captured = []

    def fake_tmux(*args, **_kwargs):
        captured.append(args)
        if args[0] == "new-session":
            return mock.Mock(returncode=0, stdout="", stderr="")
        return mock.Mock(returncode=0, stdout="", stderr="")

    with mock.patch.object(room, "tmux", side_effect=fake_tmux):
        room.open_room("agy", str(tmp_path), role="conductor")
    joined = " ".join(str(x) for x in captured[0])
    assert "--prompt-interactive" not in joined
    assert f"ROOMDECK_CONFIG={cfg}" in joined
    assert "ROOMDECK_ROLE=conductor" in joined

    # Full mode adds --prompt-interactive for agy.
    captured.clear()
    cfg.write_text(json.dumps({"stack": {"mode": "full"}}), encoding="utf-8")
    with mock.patch.object(room, "tmux", side_effect=fake_tmux):
        room.open_room("agy", str(tmp_path), role="main")
    joined = " ".join(str(x) for x in captured[0])
    assert "--prompt-interactive" in joined
    assert "roomdeck/roles/talk.md" in joined
    assert "ROOMDECK_ROLE=talk" in joined

    # Worker room opened with role=None gets ROOMDECK_ROLE=worker.
    captured.clear()
    with mock.patch.object(room, "tmux", side_effect=fake_tmux):
        room.open_room("claude", str(tmp_path))
    joined = " ".join(str(x) for x in captured[0])
    assert "ROOMDECK_ROLE=worker" in joined

    # Live tmux round-trip with stand-in CLI invoking deck-hook.
    try:
        out_file = tmp_path / "hook-out.json"
        hook_bin = str(ROOT / "bin" / "deck-hook")
        res = room.tmux(
            "new-session", "-d", "-s", "conductor",
            "-e", f"ROOMDECK_ROOM=conductor",
            "-e", f"ROOMDECK_ROLE=conductor",
            "-e", f"ROOMDECK_CONFIG={cfg}",
            "-e", f"ROOMDECK_HOOK_DIR={tmp_path / 'hooks'}",
            "bash", "-c", f"echo '{{\"session_id\":\"live-1\"}}' | {hook_bin} claude SessionStart > {out_file}; sleep 5",
        )
        assert res.returncode == 0, res.stderr
        for _ in range(20):
            if out_file.is_file() and out_file.stat().st_size > 0:
                break
            time.sleep(0.1)
        data = json.loads(out_file.read_text(encoding="utf-8"))
        assert "Role: Conductor" in data["hookSpecificOutput"]["additionalContext"]
    finally:
        room.tmux("kill-server")

    after = _tree_hashes(fake_home)
    assert after == before, "Sample home directory was mutated!"
