import re
import unittest
from pathlib import Path
from unittest import mock

from roomdeck import hooks, room, server
from roomdeck.chatlog import codex

ROOT = Path(__file__).resolve().parent.parent
DECK_JS = ROOT / "roomdeck" / "static" / "deck.js"
CHAT_JS = ROOT / "roomdeck" / "static" / "chat.js"


class TestV042DeckJsInvariants(unittest.TestCase):
    def setUp(self):
        self.text = DECK_JS.read_text(encoding="utf-8")

    def test_no_undefined_this_or_deck_method_calls(self):
        defined = set()
        for m in re.finditer(r"^\s{2}(?:async\s+)?([A-Za-z_]\w*)\s*\([^)]*\)\s*\{", self.text, re.M):
            defined.add(m.group(1))
        for m in re.finditer(
            r"^\s{2}([A-Za-z_]\w*)\s*:\s*(?:async\s+)?(?:function|\([^)]*\)\s*=>|[A-Za-z_]\w*\s*=>)",
            self.text,
            re.M,
        ):
            defined.add(m.group(1))
        for m in re.finditer(r"\b(?:this|deck)\.([A-Za-z_]\w*)\s*=", self.text):
            defined.add(m.group(1))
        builtins = {"constructor", "if", "for", "while", "switch", "catch", "return", "super"}

        missing = {}
        for i, line in enumerate(self.text.splitlines(), 1):
            for m in re.finditer(r"\b(?:this\.deck|this|deck)\.([A-Za-z_]\w*)\s*\(", line):
                name = m.group(1)
                if name not in defined and name not in builtins:
                    missing.setdefault(name, []).append(i)
        self.assertEqual(missing, {}, f"Undefined this/deck method calls: {missing}")

    def test_dead_page_and_gk_symbols_removed(self):
        for symbol in (
            "reportPage",
            "showPage",
            "refreshGkIfEmpty",
            "openGk",
            "closeGkRoom",
            "loadGkSummary",
            "GK_OPTION",
            "GK_FIXED",
            "isGkRoomName",
            "isGkWorkRoomName",
            "this.roomId(",
        ):
            self.assertNotIn(symbol, self.text, f"Stale symbol still present in deck.js: {symbol}")

    def test_refresh_stores_etag_after_render_and_logs_errors(self):
        m = re.search(r"async refresh\(\) \{(.*?)\n  \},", self.text, re.S)
        self.assertIsNotNone(m)
        body = m.group(1)
        render_pos = body.find("this.renderRooms()")
        etag_assign_pos = body.find("this._snapshotEtag = etag")
        self.assertGreater(render_pos, 0)
        self.assertGreater(etag_assign_pos, render_pos)
        self.assertIn("console.error(", body)

    def test_close_personal_room_uses_row_id(self):
        m = re.search(r"async closePersonalRoom\([^)]*\) \{(.*?)\n  \},", self.text, re.S)
        self.assertIsNotNone(m)
        body = m.group(1)
        self.assertIn("id: sessionRef || row?.id", body)
        self.assertNotIn("this.roomId", body)
        self.assertNotIn("session_ref", body)

    def test_frontend_uses_id_not_session_ref_and_stop_sends_array(self):
        self.assertNotIn("session_ref", self.text)
        chat_text = CHAT_JS.read_text(encoding="utf-8")
        self.assertNotIn("session_ref", chat_text)
        self.assertIn("keys: ['Escape']", chat_text)
        self.assertIn("id: target.sessionRef", chat_text)


class TestV042CodexSubmitWait(unittest.TestCase):
    def test_submit_text_waits_at_least_enter_pause_s_for_codex_short_text(self):
        sleeps = []
        with mock.patch.object(server, "read_gate"), \
             mock.patch.object(server, "send_text"), \
             mock.patch.object(server, "send_keys"), \
             mock.patch.object(server.room, "effective_client", return_value="codex"), \
             mock.patch.object(server.room, "should_paste_text", return_value=False), \
             mock.patch.object(server.time, "sleep", side_effect=lambda s: sleeps.append(s)), \
             mock.patch.dict(server._LAST_ACTION_RESPONDED_AT, {}, clear=True):
            server.submit_text("room-1", "hello")
        self.assertTrue(any(s >= 0.25 for s in sleeps), f"Expected sleep >= 0.25s, got {sleeps}")

    def test_submit_text_keeps_claude_short_wait(self):
        sleeps = []
        with mock.patch.object(server, "read_gate"), \
             mock.patch.object(server, "send_text"), \
             mock.patch.object(server, "send_keys"), \
             mock.patch.object(server.room, "effective_client", return_value="claude"), \
             mock.patch.object(server.room, "should_paste_text", return_value=False), \
             mock.patch.object(server.time, "sleep", side_effect=lambda s: sleeps.append(s)), \
             mock.patch.dict(server._LAST_ACTION_RESPONDED_AT, {}, clear=True):
            server.submit_text("room-1", "hello")
        self.assertEqual(sleeps, [0.02])


class TestV042CodexAgentsMdFilter(unittest.TestCase):
    def test_filters_agents_md_instructions_user_message(self):
        parser = codex.Parser()
        parser.last_assistant_text = "prior"
        events = parser.feed({
            "type": "response_item",
            "timestamp": "2026-12-30T03:00:00Z",
            "payload": {
                "type": "message",
                "role": "user",
                "content": [{"type": "input_text", "text": "# AGENTS.md instructions for /tmp/repo\n\n<INSTRUCTIONS>\nbody"}],
            },
        })
        self.assertEqual(events, [])
        self.assertFalse(parser.open_turn)
        self.assertEqual(parser.last_assistant_text, "prior")

    def test_keeps_normal_user_message(self):
        parser = codex.Parser()
        events = parser.feed({
            "type": "response_item",
            "timestamp": "2026-12-30T03:00:01Z",
            "payload": {
                "type": "message",
                "role": "user",
                "content": [{"type": "input_text", "text": "Please check README.md"}],
            },
        })
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["kind"], "user")
        self.assertEqual(events[0]["text"], "Please check README.md")
        self.assertTrue(parser.open_turn)

    def test_keeps_plain_agents_md_heading_without_instructions_tag(self):
        parser = codex.Parser()
        text = "# AGENTS.md instructions\nPlease summarize this section."
        events = parser.feed({
            "type": "response_item",
            "timestamp": "2026-12-30T03:00:02Z",
            "payload": {
                "type": "message",
                "role": "user",
                "content": [{"type": "input_text", "text": text}],
            },
        })
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["kind"], "user")
        self.assertEqual(events[0]["text"], text)
        self.assertTrue(parser.open_turn)


class TestV042KeysAndHooks(unittest.TestCase):
    def test_keys_allowlist_includes_question_and_approval_keys(self):
        for key in (*[str(n) for n in range(1, 10)], "y", "a", "S-Left"):
            self.assertIn(key, server.KEYS)

    def test_effective_approval_skips_question_tools(self):
        for tool in ("AskUserQuestion", "request_user_input_async", "request_user_input", "ask_question"):
            with mock.patch.object(
                hooks,
                "read_hook",
                return_value={"status": "approval", "cli": "claude", "tool": tool, "ts": 100.0},
            ):
                self.assertIsNone(hooks.effective_approval("room-1", open_turn=True))
        with mock.patch.object(
            hooks,
            "read_hook",
            return_value={"status": "approval", "cli": "claude", "tool": "Bash", "summary": "ls", "ts": 100.0},
        ):
            act = hooks.effective_approval("room-1", open_turn=True)
            self.assertIsNotNone(act)
            self.assertEqual(act["tool"], "Bash")


class TestV042CodexUpdatePrompt(unittest.TestCase):
    UPDATE_SCREEN = "\n".join([
        "Update available! 0.177.4 -> 0.178.0",
        "Release notes: https://github.com/openai/codex/releases",
        "",
        "› 1. Update now (runs `npm install -g @openai/codex`)",
        "  2. Skip",
        "  3. Skip until next version",
    ])

    def test_detects_codex_update_prompt(self):
        self.assertTrue(room._is_codex_update_prompt(self.UPDATE_SCREEN))
        self.assertFalse(room._is_codex_update_prompt("› Ask Codex to do anything\n? for shortcuts"))

    def test_classify_from_returns_approval_for_codex_update_prompt(self):
        room._TUI_UPDATE_PROMPT_CACHE.clear()
        fake_res = mock.Mock(returncode=0, stdout=self.UPDATE_SCREEN)
        with mock.patch.object(room, "tmux", return_value=fake_res), \
             mock.patch.object(room.hooks, "effective_approval", return_value=None), \
             mock.patch.object(room.hooks, "read_hook", return_value=None):
            state = room.classify_from(
                "room-1",
                facts={"dead": False, "started": True, "exit": "", "command": "codex"},
                kind="codex",
                status={"bound": False},
                check=False,
            )
        self.assertEqual(state, "approval")

    def test_classify_from_returns_input_when_no_update_prompt(self):
        room._TUI_UPDATE_PROMPT_CACHE.clear()
        fake_res = mock.Mock(returncode=0, stdout="› Ask Codex to do anything")
        with mock.patch.object(room, "tmux", return_value=fake_res), \
             mock.patch.object(room.hooks, "effective_approval", return_value=None), \
             mock.patch.object(room.hooks, "read_hook", return_value=None):
            state = room.classify_from(
                "room-1",
                facts={"dead": False, "started": True, "exit": "", "command": "codex"},
                kind="codex",
                status={"bound": False},
                check=False,
            )
        self.assertEqual(state, "input")


if __name__ == "__main__":
    unittest.main()
