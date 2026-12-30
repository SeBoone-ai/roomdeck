"""Tests for F9 (/api/asks/open Discuss + typed reply), dead-API cleanup, and Codex approval readiness guard."""

from __future__ import annotations

import json
import pathlib
import re
import subprocess
import threading
import urllib.error
import urllib.request
from unittest import mock

import pytest

from roomdeck import ask_store, room, server

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _write_ask(tmp_path, ask_id="ask-12345678", text="Deploy this change?", owner="room-2"):
    asks_path = tmp_path / "asks.json"
    ask_store.save_asks(
        [
            {
                "id": ask_id,
                "kind": "ask",
                "text": text,
                "room": owner,
                "from": owner,
                "created_at": "2026-12-30T05:00:00Z",
            }
        ],
        asks_path,
    )
    return asks_path


def _has_session_side_effect(open_rooms):
    def fake_tmux(*args, **_kwargs):
        if args and args[0] == "has-session" and len(args) >= 3:
            name = args[2].lstrip("=")
            return subprocess.CompletedProcess(args, 0 if name in open_rooms else 1, "", "")
        return subprocess.CompletedProcess(args, 0, "", "")

    return fake_tmux


def test_open_ask_discuss_delivers_explain_and_records_timestamp(tmp_path, monkeypatch):
    monkeypatch.setenv("ROOMDECK_STATE", str(tmp_path))
    _write_ask(tmp_path, ask_id="ask-aabbccdd", text="Line 1\nLine 2?", owner="room-2")
    delivered = []
    with mock.patch.object(room, "tmux", side_effect=_has_session_side_effect({"room-2"})), \
         mock.patch.object(server.topics, "_deliver_line", side_effect=lambda r, l: (delivered.append((r, l)), True)[1]):
        res = server.open_ask({"id": "ask-aabbccdd"})
    assert res == {"ok": True, "room": "room-2", "id": "ask-aabbccdd", "delivered": True, "mode": "discuss"}
    assert delivered == [("room-2", "[deck->room-2] EXPLAIN ask-aabbccdd Line 1 Line 2?")]
    saved = ask_store.read_raw_asks()
    assert saved[0].get("talk_opened_at")


def test_open_ask_typed_reply_delivers_ask_reply(tmp_path, monkeypatch):
    monkeypatch.setenv("ROOMDECK_STATE", str(tmp_path))
    _write_ask(tmp_path, ask_id="ask-11223344", text="Proceed?", owner="room-3")
    delivered = []
    with mock.patch.object(room, "tmux", side_effect=_has_session_side_effect({"room-3"})), \
         mock.patch.object(server.topics, "_deliver_line", side_effect=lambda r, l: (delivered.append((r, l)), True)[1]):
        res = server.open_ask({"id": "ask-11223344", "text": "  Wait until\n tomorrow  "})
    assert res == {"ok": True, "room": "room-3", "id": "ask-11223344", "delivered": True, "mode": "reply"}
    assert delivered == [("room-3", "[deck->room-3] ASK-REPLY ask-11223344 Wait until tomorrow")]


def test_open_ask_fallback_and_errors(tmp_path, monkeypatch):
    monkeypatch.setenv("ROOMDECK_STATE", str(tmp_path))
    _write_ask(tmp_path, ask_id="ask-00000001", text="Check?", owner="room-9")
    delivered = []
    with mock.patch.object(room, "tmux", side_effect=_has_session_side_effect({"main"})), \
         mock.patch.object(server.topics, "_deliver_line", side_effect=lambda r, l: (delivered.append((r, l)), True)[1]):
        res = server.open_ask({"id": "ask-00000001", "text": "Hold"})
    assert res["room"] == "main"
    assert delivered == [("main", "[deck->main] ASK-REPLY ask-00000001 Hold (original room closed)")]

    with mock.patch.object(room, "tmux", side_effect=_has_session_side_effect(set())):
        with pytest.raises(room.RoomError) as exc_info:
            server.open_ask({"id": "ask-00000001"})
    assert exc_info.value.code == room.EXIT_UNAVAILABLE

    with pytest.raises(server.AskNotFoundError):
        server.open_ask({"id": "ask-99999999"})

    with pytest.raises(ValueError):
        server.open_ask({"id": "../bad"})

    with pytest.raises(ValueError):
        server.open_ask({"id": "ask-00000001", "text": 123})


def test_http_asks_open_endpoint(tmp_path, monkeypatch):
    monkeypatch.setenv("ROOMDECK_STATE", str(tmp_path))
    _write_ask(tmp_path, ask_id="ask-00000002", text="Ship it?", owner="main")
    httpd = server.DeckHTTPServer(("127.0.0.1", 0), server.Handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        def post(payload):
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/asks/open",
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Host": f"127.0.0.1:{server.PORT}",
                    "Origin": f"http://127.0.0.1:{server.PORT}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))

        with mock.patch.object(room, "tmux", side_effect=_has_session_side_effect({"main"})), \
             mock.patch.object(server.topics, "_deliver_line", return_value=True):
            status, body = post({"id": "ask-00000002", "text": "Yes after tests"})
        assert status == 200
        assert body == {"ok": True, "room": "main", "id": "ask-00000002", "delivered": True, "mode": "reply"}

        with pytest.raises(urllib.error.HTTPError) as err:
            post({"id": "ask-99999999"})
        assert err.value.code == 404
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_no_dangling_static_api_routes():
    server_text = (ROOT / "roomdeck/server.py").read_text(encoding="utf-8")
    server_routes = set(re.findall(r'path == "(/api/[a-zA-Z0-9_/\-]+)"', server_text))
    server_prefixes = set(re.findall(r'path\.startswith\("(/api/[a-zA-Z0-9_/\-]+)"\)', server_text))
    pat = re.compile(r'["\'`](/?api/[a-zA-Z0-9_/\-]+)')
    dangling = []
    for js_file in sorted((ROOT / "roomdeck/static").glob("*.js")):
        for lineno, line in enumerate(js_file.read_text(encoding="utf-8").splitlines(), 1):
            for match in pat.finditer(line):
                route = match.group(1)
                if not route.startswith("/"):
                    route = "/" + route
                if route not in server_routes and not any(route.startswith(pref) for pref in server_prefixes):
                    dangling.append(f"{js_file.name}:{lineno}: {route}")
    assert dangling == [], f"Dangling static /api/ references: {dangling}"


def test_deck_open_ask_forwards_text_and_clears_session_ref():
    deck_js = (ROOT / "roomdeck/static/deck.js").read_text(encoding="utf-8")
    match = re.search(r"async openAsk\(a, text = ''\)\s*\{.*?\n  \},", deck_js, re.S)
    assert match is not None
    block = match.group(0)
    assert "api/asks/open" in block
    assert "text: replyText" in block
    assert "if (false)" not in block
    assert "this.openRoom(target, this.panes.some(p => p.room === target) ? null : this.targetPane(), null);" in block


def test_codex_hook_approval_waits_for_tui_render_before_sending_key():
    hook_action = {
        "id": "hook-codex-1",
        "kind": "permission_approval",
        "cli": "codex",
        "tool": "Bash",
        "summary": "ls",
    }
    tui_prompt = {
        "id": "tui:1234567890ab",
        "kind": "permission_approval",
        "cli": "codex",
        "tool": "Bash",
        "summary": "ls",
        "source": "tui",
    }
    # Succeeds when prompt renders on second poll.
    with mock.patch.object(server.chat, "room_status", return_value={"cli": "codex", "open_turn": True}), \
         mock.patch.object(server, "effective_action", return_value=hook_action), \
         mock.patch.object(server.room, "detect_tui_approval", side_effect=[None, tui_prompt]) as m_detect, \
         mock.patch.object(server, "send_keys") as m_keys, \
         mock.patch.object(server.hooks, "mark_responded") as m_mark:
        ok = server.respond_to_action("room-1", {"action_id": "hook-codex-1", "choice": "yes"})
    assert ok is True
    assert m_detect.call_count == 2
    m_keys.assert_called_once_with("room-1", ["y"])
    m_mark.assert_called_once_with("room-1")

    # Fails cleanly without clearing hook or sending key if prompt never renders.
    with mock.patch.object(server.chat, "room_status", return_value={"cli": "codex", "open_turn": True}), \
         mock.patch.object(server, "effective_action", return_value=hook_action), \
         mock.patch.object(server, "_wait_for_tui_approval", return_value=None), \
         mock.patch.object(server.room, "invalidate_tui_approval_cache") as m_inval, \
         mock.patch.object(server, "send_keys") as m_keys, \
         mock.patch.object(server.hooks, "mark_responded") as m_mark:
        ok = server.respond_to_action("room-1", {"action_id": "hook-codex-1", "choice": "yes"})
    assert ok is False
    m_inval.assert_called_once_with("room-1")
    m_keys.assert_not_called()
    m_mark.assert_not_called()
