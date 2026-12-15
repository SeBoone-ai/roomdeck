"""Regression tests for general-purpose improvements synced on 2026-12-15."""

import io
import sys
from pathlib import Path
from unittest import mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from roomdeck import ask_store, hooks, room, server  # noqa: E402


def test_parse_tui_approval_claude_pretooluse():
    text = (
        "╭──────────────────────────────────────────╮\n"
        "│ Hook PreToolUse:Bash requires confirmation │\n"
        "│ rm -rf /tmp/test                         │\n"
        "│ Do you want to proceed?                  │\n"
        "│ ❯ 1. Yes                                 │\n"
        "│   2. No                                  │\n"
        "╰──────────────────────────────────────────╯\n"
    )
    parsed = room._parse_tui_approval(text, cli="claude")
    assert parsed is not None
    assert parsed["kind"] == "permission_approval"
    assert parsed["tool"] == "Bash"
    assert "rm -rf /tmp/test" in parsed["summary"]
    assert parsed["source"] == "tui"


def test_parse_tui_approval_codex_prompt():
    text = (
        "Would you like to make the following edits?\n"
        "  roomdeck/server.py\n"
        "1. Yes, proceed\n"
        "2. No\n"
    )
    parsed = room._parse_tui_approval(text, cli="codex")
    assert parsed is not None
    assert parsed["tool"] == "Edit"
    assert "roomdeck/server.py" in parsed["summary"]


def test_hooks_pretooluse_grace_period(tmp_path, monkeypatch):
    monkeypatch.setenv("ROOMDECK_STATE", str(tmp_path))
    hfile = hooks.hook_file("room-1")
    hfile.parent.mkdir(parents=True, exist_ok=True)
    hfile.write_text(
        '{"status":"approval","cli":"claude","event":"PreToolUse","tool":"Bash","summary":"ls","ts":1000.0}',
        encoding="utf-8",
    )
    # Within 2.0s grace period for PreToolUse, approval remains active
    assert hooks.effective_approval("room-1", log_mtime=1001.0, open_turn=True) is not None
    # Past 2.0s grace period, approval is superseded
    assert hooks.effective_approval("room-1", log_mtime=1002.5, open_turn=True) is None


def test_sanitize_drop_filename_and_save_drop(tmp_path, monkeypatch):
    monkeypatch.setenv("ROOMDECK_STATE", str(tmp_path))
    assert server.sanitize_drop_filename("../evil/notes.md") == "notes.md"
    with pytest.raises(ValueError, match="unsupported file type"):
        server.sanitize_drop_filename("script.exe")
    with pytest.raises(ValueError, match="empty file"):
        server.save_drop("empty.txt", 0, io.BytesIO(b""))

    saved = Path(server.save_drop("report.md", 5, io.BytesIO(b"hello")))
    assert saved.is_file()
    assert saved.read_bytes() == b"hello"
    assert (saved.stat().st_mode & 0o777) == 0o600


def test_ask_store_dedup_and_dismiss(tmp_path):
    asks_file = tmp_path / "asks.json"
    id1 = ask_store.submit_proposal(
        {"title": "Review A", "dedup_key": "k1", "artifact": str(tmp_path / "a.md")},
        path=asks_file,
    )
    id2 = ask_store.submit_proposal(
        {"title": "Review A v2", "dedup_key": "k1", "artifact": str(tmp_path / "a.md")},
        path=asks_file,
    )
    assert id1 == id2
    assert len(ask_store.read_raw_asks(asks_file)) == 1
    dropped = ask_store.dismiss_matching_proposals(dedup_key="k1", path=asks_file)
    assert dropped == 1
    assert ask_store.read_raw_asks(asks_file) == []


def test_respond_to_action_question_cancel():
    action = {"id": "q-1", "kind": "question", "questions": [{"question": "Continue?", "options": [{"label": "Yes"}]}]}
    with mock.patch.object(server.chat, "room_status", return_value={"cli": "claude", "pending_action": action}), \
         mock.patch.object(server, "effective_action", return_value=action), \
         mock.patch.object(server, "send_keys") as m_keys, \
         mock.patch.object(server, "send_text") as m_text, \
         mock.patch.object(server, "submit_text") as m_submit, \
         mock.patch.object(server.hooks, "mark_responded"), \
         mock.patch.object(server.room, "invalidate_tui_approval_cache"):
        ok = server.respond_to_action("room-1", {"action_id": "q-1", "choice": "esc"})
    assert ok is True
    assert m_keys.called or m_text.called
    m_submit.assert_called_once()
    assert server.CANCEL_QUESTION_TEXT in m_submit.call_args.args


def test_static_ui_sync_invariants():
    static_dir = Path(__file__).resolve().parents[1] / "roomdeck" / "static"
    index_html = (static_dir / "index.html").read_text(encoding="utf-8")
    assert "side-new-room" not in index_html
    assert "Agent Status" not in index_html

    room_ui = (static_dir / "room-ui.js").read_text(encoding="utf-8")
    assert "function createThinkingIndicator" in room_ui
    assert "function guardTwoStepButton" in room_ui

    chat_js = (static_dir / "chat.js").read_text(encoding="utf-8")
    assert "async addFiles(files)" in chat_js
    assert "dataset.choice = 'esc'" in chat_js
