"""PR 1 tests: unified readiness guard and persistent outbox queue."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from roomdeck import ask_store, chat, conductor_notices, conductor_step, hooks, room, server, topics


def _write_ask(tmp_path: Path, *, ask_id: str, owner: str = "room-1", text: str = "Proceed?", session_ref: str = "", created_at: str = "") -> Path:
    path = tmp_path / "asks.json"
    entry = {
        "id": ask_id,
        "room": owner,
        "from": owner,
        "text": text,
        "kind": "ask",
        "created_at": created_at or "2026-12-30T00:00:00Z",
    }
    if session_ref:
        entry["session_ref"] = session_ref
    ask_store.save_asks([entry], path)
    return path


def _has_session_fn(active: set[str]):
    def fake_tmux(*args, **_kwargs):
        if args[:2] == ("has-session", "-t"):
            name = args[2].lstrip("=")
            return mock.Mock(returncode=0 if name in active else 1, stdout="", stderr="")
        return mock.Mock(returncode=1, stdout="", stderr="")
    return fake_tmux


def test_readiness_blocks_unstarted_exited_shell_and_dialog(tmp_path, monkeypatch):
    monkeypatch.setenv("ROOMDECK_STATE", str(tmp_path))
    monkeypatch.setenv("ROOMDECK_HOOK_DIR", str(tmp_path / "hooks"))

    # 1. Claude started in tmux, no SessionStart record (e.g. first-run folder trust dialog).
    with mock.patch.object(room, "tmux", side_effect=_has_session_fn({"conductor"})), \
         mock.patch.object(room, "pane_facts", return_value={"dead": False, "command": "claude", "started": "100", "exit": ""}), \
         mock.patch.object(room, "kind_of", return_value="claude"), \
         mock.patch.object(chat, "room_status", return_value={"bound": False, "pending_action": None, "open_turn": False}):
        assert room.readiness_reason("conductor") == "not_started"
        assert room.is_ready_for_input("conductor") is False
        assert conductor_step.room_input_is_free("conductor") is False
        assert topics._deliver_line("conductor", "[main->conductor] PASS t-1") is False

    # 2. Claude exited back to shell (SessionStart record still lingers on disk).
    hooks.record_event("conductor", "claude", "SessionStart", {"session_id": "s1"})
    with mock.patch.object(room, "tmux", side_effect=_has_session_fn({"conductor"})), \
         mock.patch.object(room, "pane_facts", return_value={"dead": False, "command": "bash", "started": "100", "exit": "0"}), \
         mock.patch.object(room, "kind_of", return_value="claude"), \
         mock.patch.object(chat, "room_status", return_value={"bound": True, "pending_action": None, "open_turn": False}):
        assert room.readiness_reason("conductor") == "ended"
        assert room.is_ready_for_input("conductor") is False
        assert conductor_step.room_input_is_free("conductor") is False

    # 3. Claude started & SessionStart recorded & no dialog -> READY.
    with mock.patch.object(room, "tmux", side_effect=_has_session_fn({"conductor"})), \
         mock.patch.object(room, "pane_facts", return_value={"dead": False, "command": "claude", "started": "100", "exit": ""}), \
         mock.patch.object(room, "kind_of", return_value="claude"), \
         mock.patch.object(chat, "room_status", return_value={"bound": True, "pending_action": None, "open_turn": False}):
        assert room.readiness_reason("conductor") == ""
        assert room.is_ready_for_input("conductor") is True
        assert conductor_step.room_input_is_free("conductor") is True

    # 4. Pending dialog blocks readiness even with SessionStart.
    with mock.patch.object(room, "tmux", side_effect=_has_session_fn({"conductor"})), \
         mock.patch.object(room, "pane_facts", return_value={"dead": False, "command": "claude", "started": "100", "exit": ""}), \
         mock.patch.object(room, "kind_of", return_value="claude"), \
         mock.patch.object(chat, "room_status", return_value={"bound": True, "pending_action": {"kind": "question"}, "open_turn": True}):
        assert room.readiness_reason("conductor") == "pending_action"
        assert room.is_ready_for_input("conductor") is False

    # 5. Antigravity requires bound conversation.
    with mock.patch.object(room, "tmux", side_effect=_has_session_fn({"main"})), \
         mock.patch.object(room, "pane_facts", return_value={"dead": False, "command": "agy", "started": "100", "exit": ""}), \
         mock.patch.object(room, "kind_of", return_value="agy"), \
         mock.patch.object(chat, "room_status", return_value={"bound": False, "pending_action": None, "open_turn": False}):
        assert room.readiness_reason("main") == "not_started"
    with mock.patch.object(room, "tmux", side_effect=_has_session_fn({"main"})), \
         mock.patch.object(room, "pane_facts", return_value={"dead": False, "command": "agy", "started": "100", "exit": ""}), \
         mock.patch.object(room, "kind_of", return_value="agy"), \
         mock.patch.object(chat, "room_status", return_value={"bound": True, "pending_action": None, "open_turn": False}):
        assert room.is_ready_for_input("main") is True

    # 6. Shell and custom clients are never ready for automatic messages.
    for client in ("shell", "my-custom-cli"):
        with mock.patch.object(room, "tmux", side_effect=_has_session_fn({"room-1"})), \
             mock.patch.object(room, "pane_facts", return_value={"dead": False, "command": "bash", "started": "100", "exit": ""}), \
             mock.patch.object(room, "kind_of", return_value=client), \
             mock.patch.object(chat, "room_status", return_value={"bound": False, "pending_action": None, "open_turn": False}):
            assert room.readiness_reason("room-1") == "unsupported_client"
            assert room.is_ready_for_input("room-1") is False


def test_decide_ask_and_open_ask_never_target_reused_room(tmp_path, monkeypatch):
    monkeypatch.setenv("ROOMDECK_STATE", str(tmp_path))
    monkeypatch.setenv("ROOMDECK_ASKS_PATH", str(tmp_path / "asks.json"))
    _write_ask(tmp_path, ask_id="ask-11112222", owner="room-1", session_ref="$1:%1:100")

    delivered = []

    def fake_ref(name):
        return {"$1:%9:999"} and ("$1:%9:999" if name == "room-1" else "$2:%2:200")

    with mock.patch.object(room, "tmux", side_effect=_has_session_fn({"room-1", "conductor"})), \
         mock.patch.object(room, "session_ref", side_effect=fake_ref), \
         mock.patch.object(topics, "_deliver_line", side_effect=lambda r, l: (delivered.append((r, l)), True)[1]):
        res_open = server.open_ask({"id": "ask-11112222", "text": "yes please"})
        res_decide = server.decide_ask({"id": "ask-11112222", "decision": "yes"})

    assert res_open["room"] == "conductor"
    assert all(r != "room-1" for r, _ in delivered), f"leaked into reused room-1: {delivered}"
    assert any(r == "conductor" and "original room closed" in l and "ASK-REPLY ask-11112222" in l for r, l in delivered)
    assert any(r == "conductor" and "original room closed" in l and "ASK-DECISION ask-11112222 YES" in l for r, l in delivered)
    assert res_decide["ok"] is True


def test_decide_ask_legacy_card_without_session_ref_checks_created_time(tmp_path, monkeypatch):
    monkeypatch.setenv("ROOMDECK_STATE", str(tmp_path))
    monkeypatch.setenv("ROOMDECK_ASKS_PATH", str(tmp_path / "asks.json"))
    # Card created at 2026-12-30T00:00:00Z (epoch 1798588800)
    card_ts = "2026-12-30T00:00:00Z"
    _write_ask(tmp_path, ask_id="ask-22223333", owner="room-1", created_at=card_ts)
    delivered = []
    # Room created AFTER card -> treated as reused room -> route to conductor.
    with mock.patch.object(room, "tmux", side_effect=_has_session_fn({"room-1", "conductor"})), \
         mock.patch.object(room, "sessions", return_value=[{"name": "room-1", "created": "1798589000", "room": True}]), \
         mock.patch.object(topics, "_deliver_line", side_effect=lambda r, l: (delivered.append((r, l)), True)[1]):
        server.decide_ask({"id": "ask-22223333", "decision": "no"})
    assert delivered == [("conductor", "[deck->conductor] ASK-DECISION ask-22223333 NO (original room closed)")]


def test_outbox_persists_dedupes_and_retries_without_auto_step(tmp_path, monkeypatch):
    monkeypatch.setenv("ROOMDECK_STATE", str(tmp_path))
    monkeypatch.setenv("ROOMDECK_ASKS_PATH", str(tmp_path / "asks.json"))
    monkeypatch.setenv("ROOMDECK_CONFIG", str(tmp_path / "config.json"))
    (tmp_path / "config.json").write_text("{}", encoding="utf-8")
    _write_ask(tmp_path, ask_id="ask-33334444", owner="conductor")

    ready = {"conductor": False}
    sent = []

    def fake_deliver(target, line):
        if not ready.get(target):
            return False
        sent.append((target, line))
        return True

    with mock.patch.object(room, "tmux", side_effect=_has_session_fn({"conductor"})), \
         mock.patch.object(room, "is_ready_for_input", side_effect=lambda r: ready.get(r, False)), \
         mock.patch.object(topics, "_deliver_line", side_effect=fake_deliver), \
         mock.patch.object(conductor_step, "deliver_to_room", side_effect=fake_deliver):
        res = server.decide_ask({"id": "ask-33334444", "decision": "yes"})
        assert res["queued"] is True
        assert ask_store.read_raw_asks() == []
        items = topics.read_outbox()
        assert len(items) == 1
        assert items[0]["id"] == "ask-33334444:yes"

        # Duplicate enqueue is a no-op.
        topics.enqueue_outbox("ask-33334444:yes", "conductor", "[deck->conductor] ASK-DECISION ask-33334444 YES")
        assert len(topics.read_outbox()) == 1

        # Tick while still unready keeps entry.
        conductor_step.maintenance_tick()
        assert len(topics.read_outbox()) == 1
        assert sent == []

        # Become ready -> tick delivers once and clears outbox (even with auto_step OFF).
        ready["conductor"] = True
        conductor_step.maintenance_tick()
        assert sent == [("conductor", "[deck->conductor] ASK-DECISION ask-33334444 YES")]
        assert topics.read_outbox() == []


def test_maintenance_tick_retries_pass_and_notices_with_auto_step_off(tmp_path, monkeypatch):
    monkeypatch.setenv("ROOMDECK_STATE", str(tmp_path))
    monkeypatch.setenv("ROOMDECK_CONFIG", str(tmp_path / "config.json"))
    (tmp_path / "config.json").write_text("{}", encoding="utf-8")

    # Queue a PASS ticket in receipt state (never delivered yet) and a pending notice.
    with mock.patch.object(topics, "_deliver_line", return_value=False):
        t = topics.direct_pass(why="w", ctx="c", out="o", done="d", ref="main", source="src")
        assert t["sent"] is False
        n = conductor_notices.enqueue_or_deliver("room-1", "RPT", "k-1", "done art=x", deliver_fn=lambda _l: False, window_s=0)
        assert n["status"] == "not_submitted"

    delivered = []
    with mock.patch.object(room, "tmux", side_effect=_has_session_fn({"conductor"})), \
         mock.patch.object(room, "is_ready_for_input", return_value=True), \
         mock.patch.object(conductor_step, "deliver_to_room", side_effect=lambda target, line: (delivered.append((target, line)), True)[1]):
        conductor_step.maintenance_tick()

    assert any(target == "conductor" and f"PASS {t['id']} read " in line for target, line in delivered)
    assert any(target == "conductor" and "RPT k-1 done art=x" in line for target, line in delivered)
    assert conductor_notices.pending_notices() == []


def test_live_tmux_blocks_untrusted_dialog_and_exited_ai(tmp_path, monkeypatch):
    sock = str(tmp_path / "tmux.sock")
    monkeypatch.setenv("ROOMDECK_TMUX_SOCKET", sock)
    monkeypatch.setenv("ROOMDECK_STATE", str(tmp_path / "state"))
    monkeypatch.setenv("ROOMDECK_HOOK_DIR", str(tmp_path / "hooks"))
    try:
        # Simulate a stand-in claude CLI waiting at a trust dialog (no SessionStart recorded).
        res = room.tmux(
            "new-session", "-d", "-s", "conductor",
            "-e", "COCKPIT_KIND=claude",
            "-e", "ROOMDECK_ROOM=conductor",
            "bash", "-c", "tmux set-option -p -t $TMUX_PANE @roomdeck_agent_started 1; echo 'Trust folder?'; sleep 30",
        )
        assert res.returncode == 0, res.stderr
        time.sleep(0.15)
        passed = topics.direct_pass(why="w", ctx="c", out="o", done="d", ref="main", source="src")
        assert passed["sent"] is False
        pane = room.tmux("capture-pane", "-p", "-t", "=conductor:").stdout
        assert "PASS " not in pane

        # Simulate exited AI dropped to a shell.
        room.tmux("kill-session", "-t", "=conductor")
        hooks.record_event("conductor", "claude", "SessionStart", {"session_id": "stale"})
        res = room.tmux(
            "new-session", "-d", "-s", "conductor",
            "-e", "COCKPIT_KIND=claude",
            "-e", "ROOMDECK_ROOM=conductor",
            "bash", "-c", "tmux set-option -p -t $TMUX_PANE @roomdeck_agent_started 1; tmux set-option -p -t $TMUX_PANE @roomdeck_agent_exit 0; exec bash",
        )
        assert res.returncode == 0, res.stderr
        time.sleep(0.15)
        assert conductor_step.room_input_is_free("conductor") is False
        assert topics._deliver_line("conductor", "echo SHOULD_NOT_RUN") is False
    finally:
        room.tmux("kill-server")
