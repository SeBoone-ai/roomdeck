import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import install  # noqa: E402
from roomdeck import ask_store, hooks, room, topics  # noqa: E402
from roomdeck.chatlog import claude as claude_log, codex as codex_log  # noqa: E402


class ConductorRemindAndSkillsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.env = mock.patch.dict(os.environ, {
            "ROOMDECK_STATE": str(self.base / "state"),
            "ROOMDECK_HOOK_DIR": str(self.base / "state" / "hooks"),
            "ROOMDECK_ASKS_PATH": str(self.base / "state" / "asks.json"),
        })
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_hooks_settings_and_approval_lifecycle(self):
        cfg_path = hooks.claude_settings_path("work")
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        self.assertIn("PermissionRequest", data["hooks"])
        self.assertNotIn("statusLine", data)
        hooks.record_event("room-1", "claude", "PermissionRequest", {"tool_name": "Bash", "tool_input": {"command": "pytest"}})
        act = hooks.effective_approval("room-1")
        self.assertIsNotNone(act)
        self.assertEqual(act["tool"], "Bash")
        hooks.mark_responded("room-1")
        self.assertIsNone(hooks.effective_approval("room-1"))

    def test_topics_direct_pass_accept_route_and_proposal(self):
        res = topics.direct_pass(
            why="Ship feature",
            ctx="Repo clean",
            out="PR ready",
            done="Tests pass",
            ref="main",
            source="src1",
            deliver=lambda _room, _line: True,
        )
        ack = topics.accept(res["id"])
        self.assertTrue(ack.startswith(f"ACK {res['id']}"))
        topics.route("task-1", "out.md", "room-1", label="Feature")
        prop_file = self.base / "prop.json"
        prop_file.write_text(json.dumps({
            "conclusion": "Feature done",
            "recommend_title": "Review output",
            "recommend_brief": "Inspect report",
        }), encoding="utf-8")
        topics.save_proposal("task-1", str(prop_file))
        asks = ask_store.read_raw_asks()
        self.assertEqual(len(asks), 1)
        self.assertEqual(asks[0]["kind"], "proposal")
        topics.release("room-1", "task-1")
        active, _, _ = topics.card()
        self.assertNotIn("room-1 Feature", active)

    def test_install_skills_is_non_destructive(self):
        fake_home = self.base / "home"
        existing = fake_home / ".agents" / "skills" / "roomdeck-talk" / "SKILL.md"
        existing.parent.mkdir(parents=True)
        existing.write_text("user custom skill\n", encoding="utf-8")
        (fake_home / ".claude").mkdir(parents=True)
        installed = install.install_skills(home=fake_home)
        self.assertEqual(existing.read_text(encoding="utf-8"), "user custom skill\n")
        self.assertTrue((fake_home / ".agents" / "skills" / "roomdeck-conductor" / "SKILL.md").is_file())
        self.assertTrue((fake_home / ".claude" / "skills" / "roomdeck-worker" / "SKILL.md").is_file())
        self.assertNotIn(str(existing), installed)

    def test_chatlog_parsers_parse_basic_events(self):
        c_line = json.dumps({"type": "user", "message": {"role": "user", "content": "hi"}, "timestamp": "2026-12-13T00:00:00Z"})
        evs = claude_log.parse_lines([c_line])
        self.assertTrue(any(e.get("kind") == "user" for e in evs))
        x_line = json.dumps({"type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "hello"}]}})
        x_evs = codex_log.parse_lines([x_line])
        self.assertTrue(any(e.get("kind") == "user" for e in x_evs))


if __name__ == "__main__":
    unittest.main()
