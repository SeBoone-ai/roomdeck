"""PR 3 tests: project rooms core, concurrency, wake/rest, inbox durability, and HTTP guard."""
from __future__ import annotations

import concurrent.futures
import json
import os
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from roomdeck import ask_store, board, chat, hooks, idle_handover, project_rooms, room, server, topics

PID = "proj_0123456789ab"
RNAME = "pj-0123456789ab"


def _enable_flags(tmp_path: Path, monkeypatch, *, taskboard: bool = True, pj_enabled: bool = True) -> Path:
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({
        "taskboard": {"enabled": taskboard},
        "project_rooms": {"enabled": pj_enabled, "idle_minutes": 30, "max_awake": 3, "rest_timeout_minutes": 15},
    }), encoding="utf-8")
    monkeypatch.setenv("ROOMDECK_CONFIG", str(cfg))
    monkeypatch.setenv("ROOMDECK_STATE", str(tmp_path / "state"))
    monkeypatch.setenv("ROOMDECK_HOOK_DIR", str(tmp_path / "hooks"))
    monkeypatch.setenv("ROOMDECK_ASKS_PATH", str(tmp_path / "state" / "asks.json"))
    return cfg


def test_feature_flag_defaults_off_and_room_regex(tmp_path, monkeypatch):
    monkeypatch.setenv("ROOMDECK_CONFIG", str(tmp_path / "missing.json"))
    monkeypatch.setenv("ROOMDECK_STATE", str(tmp_path / "state"))
    assert project_rooms.is_enabled() is False

    _enable_flags(tmp_path, monkeypatch, taskboard=True, pj_enabled=False)
    assert project_rooms.is_enabled() is False

    _enable_flags(tmp_path, monkeypatch, taskboard=False, pj_enabled=True)
    assert project_rooms.is_enabled() is False

    _enable_flags(tmp_path, monkeypatch, taskboard=True, pj_enabled=True)
    assert project_rooms.is_enabled() is True

    # Kill switch disables immediately.
    project_rooms.kill_switch_path().parent.mkdir(parents=True, exist_ok=True)
    project_rooms.kill_switch_path().write_text("1", encoding="utf-8")
    assert project_rooms.is_enabled() is False

    assert room.is_room(RNAME) is True
    assert room.is_project_room(RNAME) is True
    assert RNAME not in room.WORK
    assert room.is_room("pj-short") is False
    assert room.project_room_name(PID) == RNAME
    assert room.project_id_from_room(RNAME) == PID
    with pytest.raises(room.RoomError):
        room.project_room_name("proj_NOTHEX")


def test_open_project_room_duplicate_error_and_claude_base_role(tmp_path, monkeypatch):
    _enable_flags(tmp_path, monkeypatch)
    # project role uses base settings (like main/conductor), not work settings.
    sp = hooks.claude_settings_path(role="project")
    assert sp.name == "claude-settings-base.json"

    def fake_tmux(*args, **_kwargs):
        if args[0] == "new-session":
            return mock.Mock(returncode=1, stdout="", stderr="duplicate session: pj-0123456789ab")
        return mock.Mock(returncode=0, stdout="", stderr="")

    with mock.patch.object(room, "tmux", side_effect=fake_tmux):
        with pytest.raises(room.RoomError) as exc_info:
            room.open_room("claude", str(tmp_path), name="Alpha", role="project", project_id=PID)
    assert f"{RNAME} is already open" in str(exc_info.value)


def test_ten_parallel_wakes_create_one_session_and_keep_repo_clean(tmp_path, monkeypatch):
    _enable_flags(tmp_path, monkeypatch)
    repo_dir = tmp_path / "user-repo"
    repo_dir.mkdir()
    sock = str(tmp_path / "tmux.sock")
    monkeypatch.setenv("ROOMDECK_TMUX_SOCKET", sock)
    fake_meta = {"id": PID, "name": "Alpha", "work_dir": str(repo_dir), "archived": False}

    def open_shell_project(client, directory, name="", role=None, *, permission_mode=None, project_id=None):
        return room._open_room("shell", [], directory, name, role, project_id=project_id)

    try:
        with mock.patch.object(project_rooms, "lookup_project", return_value=fake_meta), \
             mock.patch.object(room, "open_room", side_effect=open_shell_project):
            with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
                results = list(pool.map(lambda i: project_rooms.wake(PID, reason=f"r{i}", client="shell"), range(10)))
        assert all(r["status"] == "ok" and r["room"] == RNAME for r in results)
        sessions = [s for s in room.sessions() if s["name"] == RNAME]
        assert len(sessions) == 1
        # User repo stays completely untouched.
        assert list(repo_dir.iterdir()) == []
        # State directory permissions are 0700 / 0600.
        pdir = project_rooms.root_dir()
        assert stat.S_IMODE(pdir.stat().st_mode) == 0o700
        assert stat.S_IMODE(project_rooms.records_path().stat().st_mode) == 0o600
        assert project_rooms.handoff_path(PID).is_file()
        handoff_text = project_rooms.handoff_path(PID).read_text(encoding="utf-8")
        for heading in ("# Alpha", "## Goal", "## Current state", "## Decisions", "## Open questions", "## Running and paused workers", "## Next step"):
            assert heading in handoff_text
    finally:
        room.tmux("kill-server")


def test_outbox_for_resting_project_room_enqueues_and_delivers_after_restart(tmp_path, monkeypatch):
    _enable_flags(tmp_path, monkeypatch)
    topics.enqueue_outbox("ask-999:yes", RNAME, "[deck->pj] ASK-DECISION ask-999 YES")

    wakes = []
    with mock.patch.object(project_rooms, "wake", side_effect=lambda pid, **kw: (wakes.append(pid), {"status": "ok"})[1]):
        res = topics.flush_outbox()
    assert res["sent"] == ["ask-999:yes"]
    assert wakes == [PID]
    pending = project_rooms.pending_inbox(PID)
    assert len(pending) == 1
    assert pending[0]["id"] == "outbox-ask-999:yes"

    # Simulate restart: item stays undelivered until deliver_wake succeeds.
    assert project_rooms.deliver_wake(PID, deliver_fn=lambda _r, _l: False) is False
    assert len(project_rooms.pending_inbox(PID)) == 1
    assert project_rooms.deliver_wake(PID, deliver_fn=lambda r, l: r == RNAME and f"WAKE {PID}" in l) is True
    assert project_rooms.pending_inbox(PID) == []


def test_rest_guards_cancel_and_timeout_fallback(tmp_path, monkeypatch):
    _enable_flags(tmp_path, monkeypatch)
    project_rooms.ensure_handoff(PID, "Alpha")
    hpath = project_rooms.handoff_path(PID)
    hpath.write_text("# Alpha\n## Goal\nOriginal goal text.\n", encoding="utf-8")
    with project_rooms._locked("rooms"):
        project_rooms._save_records_unlocked({
            PID: {"project_id": PID, "client": "claude", "room_id": "r1", "last_woken_at": "2026-12-30T00:00:00Z", "rest_requested_at": "", "last_error": ""}
        })

    live = {RNAME: {"name": RNAME, "created": "100"}}

    # 1. Active in-CLI timer blocks rest.
    with mock.patch.object(chat, "room_status", return_value={"open_turn": False, "pending_action": None}), \
         mock.patch.object(room, "classify", return_value="input"), \
         mock.patch.object(idle_handover, "room_has_active_timer", return_value=True):
        assert project_rooms.may_rest(PID, live=live) is False

    # 2. Open worker question blocks rest.
    project_rooms.save_questions(PID, [{"id": "q-1", "job_key": "k1", "room": "room-1", "session_ref": "$1:%1:1", "text": "Which branch?"}])
    with mock.patch.object(chat, "room_status", return_value={"open_turn": False, "pending_action": None}), \
         mock.patch.object(room, "classify", return_value="input"), \
         mock.patch.object(idle_handover, "room_has_active_timer", return_value=False):
        assert project_rooms.may_rest(PID, live=live) is False

    # 3. Queued inbox item blocks rest.
    project_rooms.save_questions(PID, [])
    project_rooms.enqueue_inbox(PID, "in-1", "pass", {"ticket": "t-1"})
    with mock.patch.object(chat, "room_status", return_value={"open_turn": False, "pending_action": None}), \
         mock.patch.object(room, "classify", return_value="input"), \
         mock.patch.object(idle_handover, "room_has_active_timer", return_value=False):
        assert project_rooms.may_rest(PID, live=live) is False

    # 4. New item cancels an active rest request.
    with project_rooms._locked("rooms"):
        recs = project_rooms._read_records_unlocked()
        recs[PID]["rest_requested_at"] = "2026-12-30T01:00:00Z"
        project_rooms._save_records_unlocked(recs)
    with mock.patch.object(project_rooms, "_live_sessions_map", return_value=live):
        r1 = project_rooms.rest_step(now=1798593000)
    assert r1["cancelled"] == [PID]
    assert project_rooms.read_records()[PID]["rest_requested_at"] == ""

    # 5. Timeout (15m) appends fallback block without altering original text and closes room.
    project_rooms.mark_delivered(PID, ["in-1"])
    req_ts = 1798592400.0
    os.utime(hpath, (req_ts - 60, req_ts - 60))
    with project_rooms._locked("rooms"):
        recs = project_rooms._read_records_unlocked()
        recs[PID]["rest_requested_at"] = project_rooms._now_iso(req_ts)
        project_rooms._save_records_unlocked(recs)
    with mock.patch.object(project_rooms, "_live_sessions_map", return_value=live), \
         mock.patch.object(chat, "room_status", return_value={"open_turn": False, "pending_action": None}), \
         mock.patch.object(project_rooms, "_close_project_room", return_value=True):
        r2 = project_rooms.rest_step(now=req_ts + 901)
    assert r2["closed"] == [PID]
    final_text = hpath.read_text(encoding="utf-8")
    assert "Original goal text." in final_text
    assert project_rooms.AUTO_REST_MARKER in final_text


def test_rest_all_escalates_open_questions_and_cli_ls(tmp_path, monkeypatch):
    _enable_flags(tmp_path, monkeypatch)
    project_rooms.save_questions(PID, [{"id": "q-1", "job_key": "k1", "room": "room-1", "session_ref": "$1:%1:1", "text": "Deploy now?"}])
    with project_rooms._locked("rooms"):
        project_rooms._save_records_unlocked({PID: {"project_id": PID, "client": "claude", "room_id": "", "last_woken_at": "", "rest_requested_at": "", "last_error": ""}})
    with mock.patch.object(project_rooms, "_close_project_room", return_value=False):
        res = project_rooms.rest(all_projects=True)
    assert res["escalated"] == 1
    asks = ask_store.read_raw_asks()
    assert len(asks) == 1
    assert asks[0]["text"] == "Deploy now?"

    cli = str(ROOT / "bin" / "roomdeck-project")
    proc = subprocess.run([cli, "ls", "--json"], capture_output=True, text=True)
    assert proc.returncode == 0
    rows = json.loads(proc.stdout)
    assert rows[0]["project"] == PID
    assert rows[0]["state"] == "resting"


def test_http_wake_endpoint_guards(tmp_path, monkeypatch):
    _enable_flags(tmp_path, monkeypatch, taskboard=True, pj_enabled=False)
    httpd = server.DeckHTTPServer(("127.0.0.1", 0), server.Handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        import http.client
        with mock.patch.object(server.Handler, "_allowed", return_value=True):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            # Flag OFF -> 404
            conn.request("POST", "/api/project-rooms/wake", body=json.dumps({"project": PID}), headers={"Content-Type": "application/json"})
            resp = conn.getresponse()
            resp.read()
            assert resp.status == 404

            # Flag ON -> rejects extra keys & bad ID, accepts valid project only.
            _enable_flags(tmp_path, monkeypatch, taskboard=True, pj_enabled=True)
            conn.request("POST", "/api/project-rooms/wake", body=json.dumps({"project": PID, "client": "shell"}), headers={"Content-Type": "application/json"})
            resp = conn.getresponse()
            resp.read()
            assert resp.status == 400

            with mock.patch.object(project_rooms, "wake", return_value={"status": "ok", "project": PID, "room": RNAME}):
                conn.request("POST", "/api/project-rooms/wake", body=json.dumps({"project": PID}), headers={"Content-Type": "application/json"})
                resp = conn.getresponse()
                data = json.loads(resp.read())
                assert resp.status == 200
                assert data["room"] == RNAME
    finally:
        httpd.shutdown()
        httpd.server_close()
