"""Tests for ! (bang) shell command submission and chat display."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from roomdeck import chat, room, server  # noqa: E402
from roomdeck.chatlog import claude as claude_log  # noqa: E402
from roomdeck.chatlog import codex as codex_log  # noqa: E402


def test_submit_text_bang_command_uses_at_least_150ms_settle(monkeypatch):
    sleeps = []
    monkeypatch.setattr(server, "read_gate", lambda *a, **kw: "input")
    monkeypatch.setattr(server, "send_text", lambda *a, **kw: None)
    monkeypatch.setattr(server, "send_keys", lambda *a, **kw: None)
    monkeypatch.setattr(room, "effective_client", lambda s: "codex")
    monkeypatch.setattr(server.time, "sleep", lambda s: sleeps.append(s))

    server.submit_text("room-1", "!pwd")

    assert any(s >= 0.15 for s in sleeps)


def test_submit_text_bang_command_sends_leading_bang_separately(monkeypatch):
    sent = []

    def fake_send_text(session, text, *, paste=False):
        sent.append(("text", session, text))

    def fake_send_keys(session, keys):
        sent.append(("keys", session, list(keys)))

    monkeypatch.setattr(server, "read_gate", lambda *a, **kw: "input")
    monkeypatch.setattr(server, "send_text", fake_send_text)
    monkeypatch.setattr(server, "send_keys", fake_send_keys)
    monkeypatch.setattr(room, "effective_client", lambda s: "codex")
    monkeypatch.setattr(server.time, "sleep", lambda s: None)

    server.submit_text("room-1", "!pwd")

    assert sent == [
        ("text", "room-1", "!"),
        ("text", "room-1", "pwd"),
        ("keys", "room-1", ["Enter"]),
    ]


def test_submit_text_bare_bang_does_not_send_empty_remainder(monkeypatch):
    sent = []
    monkeypatch.setattr(server, "read_gate", lambda *a, **kw: "input")
    monkeypatch.setattr(server, "send_text", lambda s, t, **kw: sent.append(("text", t)))
    monkeypatch.setattr(server, "send_keys", lambda s, k: sent.append(("keys", list(k))))
    monkeypatch.setattr(room, "effective_client", lambda s: "agy")
    monkeypatch.setattr(server.time, "sleep", lambda s: None)

    server.submit_text("room-1", "!")

    assert sent == [("text", "!"), ("keys", ["Enter"])]


def test_claude_parser_bang_command_events():
    p = claude_log.Parser()
    ev1 = p.feed({
        "type": "user",
        "timestamp": "2026-12-13T11:45:46Z",
        "message": {"role": "user", "content": "<bash-input>pwd</bash-input>"},
    })
    assert not p.open_turn
    assert len(ev1) == 2
    assert ev1[0]["kind"] == "user"
    assert ev1[0]["text"] == "!pwd"
    assert ev1[1]["kind"] == "tool"
    assert ev1[1]["name"] == "!"
    assert ev1[1]["summary"] == "pwd"

    ev2 = p.feed({
        "type": "user",
        "timestamp": "2026-12-13T11:45:47Z",
        "message": {"role": "user", "content": "<bash-stdout>/tmp/dir</bash-stdout><bash-stderr></bash-stderr>"},
    })
    assert not p.open_turn
    assert len(ev2) == 1
    assert ev2[0]["kind"] == "result"
    assert ev2[0]["id"] == ev1[1]["id"]
    assert ev2[0]["status"] == "ok"
    assert ev2[0]["text"] == "/tmp/dir"


def test_codex_parser_bang_command_events():
    p = codex_log.Parser()
    p.feed({"type": "event_msg", "payload": {"type": "task_started"}})
    evs = p.feed({
        "type": "response_item",
        "timestamp": "2026-12-13T11:48:44Z",
        "payload": {
            "type": "message",
            "id": "msg_1",
            "role": "user",
            "content": [{
                "type": "input_text",
                "text": (
                    "<user_shell_command>\n<command>\npwd\n</command>\n"
                    "<result>\nExit code: 0\nDuration: 0.0100 seconds\nOutput:\n/tmp/dir\n\n</result>\n"
                    "</user_shell_command>"
                ),
            }],
        },
    })
    assert not p.open_turn
    assert [e["kind"] for e in evs] == ["user", "tool", "result"]
    assert evs[0]["text"] == "!pwd"
    assert evs[1]["name"] == "!"
    assert evs[1]["summary"] == "pwd"
    assert evs[2]["status"] == "ok"
    assert evs[2]["text"] == "/tmp/dir"
    assert evs[2]["exit"] == 0


def test_chat_synthetic_bang_events_and_agy_pane_parse():
    cur = chat.push_synthetic_event("test-room-bang", {"kind": "user", "text": "!pwd"})
    events, next_cur = chat.read_synthetic_events("test-room-bang", 0)
    assert next_cur == cur
    assert events[-1]["text"] == "!pwd"

    pane_text = "\n".join([
        "  ok",
        "",
        "● ! pwd",
        "  ⎿  /tmp/bang-test-dir",
        "",
        "────────────────────────────────────────────────────────────────────────────────",
        ">",
    ])
    done, out = chat.extract_agy_bang_output(pane_text, "pwd")
    assert done is True
    assert out == "/tmp/bang-test-dir"


def test_chat_js_plan_mode_does_not_prefix_bang_command():
    js = (ROOT / "roomdeck" / "static" / "chat.js").read_text(encoding="utf-8")
    assert "!raw.startsWith('!')" in js


def test_bang_sidecar_persists_across_restart_and_merges_chronologically(tmp_path, monkeypatch):
    monkeypatch.setenv("ROOMDECK_STATE", str(tmp_path))
    conv = "11111111-1111-1111-1111-111111111111"
    s1 = chat.push_synthetic_event("main", {"at": "2026-12-13T12:04:16Z", "kind": "user", "text": "!date"}, conv=conv)
    s2 = chat.push_synthetic_event("main", {"at": "2026-12-13T12:04:16Z", "kind": "tool", "id": "b1", "name": "!"}, conv=conv)
    s3 = chat.push_synthetic_event("main", {"at": "2026-12-13T12:04:16Z", "kind": "result", "id": "b1", "name": "!", "status": "ok", "text": "2026-12-13 21:04:16"}, conv=conv)
    assert s1 < s2 < s3

    chat._SYNTHETIC_EVENTS.clear()
    loaded, cursor = chat.read_synthetic_events("main", 0, conv=conv)
    assert cursor == s3
    assert [e["kind"] for e in loaded] == ["user", "tool", "result"]
    assert loaded[2]["text"] == "2026-12-13 21:04:16"

    transcript = [
        {"at": "2026-12-13T12:04:00Z", "kind": "assistant", "text": "before"},
        {"at": "2026-12-13T12:05:00Z", "kind": "assistant", "text": "after"},
    ]
    merged = chat.merge_events_chronologically(transcript, loaded)
    assert [e["kind"] for e in merged] == ["assistant", "user", "tool", "result", "assistant"]


def test_extract_agy_bang_result_wrapped_multiline_and_truncated():
    pane_text = "\n".join([
        "● ! python3 -c 'print(\"hello\\n\\nworld\")'",
        "  wrapped_arg",
        "  ⎿  hello",
        "",
        "     world",
        "────────────────────────────────────────",
        ">",
    ])
    done, out, truncated = chat.extract_agy_bang_result(pane_text, 'python3 -c \'print("hello\\n\\nworld")\' wrapped_arg')
    assert done is True
    assert truncated is False
    assert "hello\n\n     world" == out

    huge = "● ! big\n  ⎿  " + ("x" * (chat.BANG_OUTPUT_MAX + 500)) + "\n────\n>"
    done2, out2, trunc2 = chat.extract_agy_bang_result(huge, "big")
    assert done2 is True
    assert trunc2 is True
    assert len(out2) <= chat.BANG_OUTPUT_MAX + 32


def test_capture_agy_bang_output_timeout_emits_error_result(tmp_path, monkeypatch):
    monkeypatch.setenv("ROOMDECK_STATE", str(tmp_path))
    conv = "22222222-2222-2222-2222-222222222222"
    monkeypatch.setattr(server.room, "tmux", lambda *a, **kw: mock.Mock(returncode=0, stdout="● ! sleep 30\n"))
    monkeypatch.setattr(server.time, "sleep", lambda s: None)
    ticks = iter([0.0, 0.5, 99.0])
    monkeypatch.setattr(server.time, "monotonic", lambda: next(ticks, 99.0))

    server._capture_agy_bang_output("main", "sleep 30", "agy-bang-to", "2026-12-13T12:04:16Z", conv=conv, timeout_s=1.0)
    evs, _ = chat.read_synthetic_events("main", 0, conv=conv)
    assert len(evs) == 1
    assert evs[0]["kind"] == "result"
    assert evs[0]["status"] == "error"


def test_non_agy_clients_do_not_emit_synthetic_bang_events(tmp_path, monkeypatch):
    monkeypatch.setenv("ROOMDECK_STATE", str(tmp_path))
    monkeypatch.setattr(server, "read_gate", lambda *a, **kw: "input")
    monkeypatch.setattr(server, "send_text", lambda *a, **kw: None)
    monkeypatch.setattr(server, "send_keys", lambda *a, **kw: None)
    monkeypatch.setattr(server.time, "sleep", lambda s: None)
    for cli in ("claude", "codex"):
        monkeypatch.setattr(server.room, "effective_client", lambda s, c=cli: c)
        server.submit_text("room-1", "!date")
    evs, _ = chat.read_synthetic_events("room-1", 0)
    assert evs == []


def test_chat_js_renders_bang_outside_tool_group_and_clears_thinking():
    js = (ROOT / "roomdeck" / "static" / "chat.js").read_text(encoding="utf-8")
    assert "bang-blk" in js
    assert "ev.name === '!'" in js
