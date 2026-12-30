"""Tests for PR 6: fresh-install full-stack default, --full/--simple, and upgrade/rollback safety."""
from __future__ import annotations

import concurrent.futures
import http.client
import json
import os
from pathlib import Path
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import install  # noqa: E402
from roomdeck import ask_store, project_rooms, room  # noqa: E402
from roomdeck.board import store as board_store  # noqa: E402


class StackModesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.source = self.home / "src"
        self.source.mkdir()
        for name in ("launch.sh", "launch.ps1", "install.py"):
            shutil.copy2(ROOT / name, self.source)
        shutil.copytree(ROOT / "roomdeck", self.source / "roomdeck")
        shutil.copytree(ROOT / "bin", self.source / "bin")
        shutil.copytree(ROOT / "skills", self.source / "skills")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        self.state = self.home / "state"
        self.config = self.home / "cfg" / "config.json"
        self.tools = self.home / "bin"
        self.tools.mkdir()
        for name in ("tmux", "python3", "bash", "sh", "dirname"):
            (self.tools / name).symlink_to(shutil.which(name))
        self.env = dict(
            HOME=str(self.home),
            SHELL="/bin/sh",
            PATH=str(self.tools),
            ROOMDECK_CONFIG=str(self.config),
            ROOMDECK_STATE=str(self.state),
            ROOMDECK_PORT=str(self.port),
            TERM="xterm",
        )
        self.addCleanup(self.cleanup_servers)

    def cleanup_servers(self):
        for name in ("web.sock", "rooms.sock"):
            subprocess.run(["tmux", "-S", str(self.state / name), "kill-server"], capture_output=True)

    def _add_fake_ai(self, name="claude"):
        script = self.tools / name
        script.write_text("#!/bin/sh\nwhile true; do sleep 60; done\n", encoding="utf-8")
        script.chmod(0o755)

    def _launch(self, *args, ok=True):
        run = subprocess.run(
            ["/bin/sh", "launch.sh", *args],
            cwd=self.source,
            env=self.env,
            text=True,
            capture_output=True,
            timeout=35,
        )
        self.assertEqual(run.returncode == 0, ok, run.stdout + run.stderr)
        return run.stdout + run.stderr

    def _api_rooms(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request("GET", "/api/rooms")
            res = conn.getresponse()
            self.assertEqual(res.status, 200)
            return json.load(res)
        finally:
            conn.close()

    def test_fresh_install_full_stack_with_fake_ai(self):
        self._add_fake_ai("claude")
        self._launch()
        self.assertTrue(self.config.is_file())
        self.assertEqual(stat.S_IMODE(self.config.stat().st_mode), 0o600)
        cfg = json.loads(self.config.read_text(encoding="utf-8"))
        self.assertEqual(cfg["stack"]["mode"], "full")
        self.assertTrue(cfg["taskboard"]["enabled"])
        self.assertTrue(cfg["foundry"]["enabled"])
        self.assertTrue(cfg["project_rooms"]["enabled"])
        self.assertTrue(cfg["conductor"]["auto_step"])
        data = self._api_rooms()
        names = {r["name"] for r in data["rooms"]}
        self.assertIn("main", names)
        self.assertIn("conductor", names)
        self.assertTrue(data["taskboardEnabled"])
        self.assertTrue(data["foundryEnabled"])

    def test_fresh_install_simple_mode(self):
        self._add_fake_ai("claude")
        self._launch("--simple")
        cfg = json.loads(self.config.read_text(encoding="utf-8"))
        self.assertEqual(cfg, {"stack": {"mode": "simple"}})
        data = self._api_rooms()
        self.assertEqual([r["name"] for r in data["rooms"]], ["main"])
        self.assertFalse(data["taskboardEnabled"])
        self.assertFalse(data["foundryEnabled"])

    def test_fresh_install_without_ai_skips_conductor(self):
        out = self._launch()
        self.assertIn("No AI client found", out)
        data = self._api_rooms()
        self.assertEqual([r["name"] for r in data["rooms"]], ["main"])

    def test_existing_config_untouched_and_full_preserves_false_and_symlink(self):
        target = self.home / "real-config.json"
        original_bytes = json.dumps({
            "taskboard": {"enabled": False},
            "conductor": {"notice_window_seconds": 42},
            "custom_key": "keep-me",
        }, indent=2).encode("utf-8") + b"\n"
        target.write_bytes(original_bytes)
        os.chmod(target, 0o600)
        self.config.parent.mkdir(parents=True, exist_ok=True)
        self.config.symlink_to(target)

        # Plain launch must leave existing config byte-identical
        self._launch()
        self.assertEqual(target.read_bytes(), original_bytes)

        # --full adds missing keys, keeps explicit false/custom/unknown, preserves symlink
        out = self._launch("--full")
        self.assertTrue(self.config.is_symlink())
        self.assertEqual(self.config.resolve(), target.resolve())
        self.assertIn("Kept taskboard.enabled=false from your config", out)
        self.assertIn("Project rooms stay inactive", out)
        updated = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual(updated["stack"]["mode"], "full")
        self.assertFalse(updated["taskboard"]["enabled"])
        self.assertTrue(updated["foundry"]["enabled"])
        self.assertEqual(updated["conductor"]["notice_window_seconds"], 42)
        self.assertEqual(updated["custom_key"], "keep-me")
        backups = list(target.parent.glob("real-config.json.bak-*"))
        self.assertEqual(len(backups), 1)

        # --simple changes only stack.mode
        self._launch("--simple")
        after_simple = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual(after_simple["stack"]["mode"], "simple")
        self.assertEqual(after_simple["custom_key"], "keep-me")

    def test_invalid_json_and_conflicting_flags_fail_cleanly(self):
        self.config.parent.mkdir(parents=True, exist_ok=True)
        self.config.write_text("{not valid json", encoding="utf-8")
        out = self._launch("--full", ok=False)
        self.assertIn(str(self.config), out)
        self.assertEqual(self.config.read_text(encoding="utf-8"), "{not valid json")
        for flags in (("--full", "--simple"), ("--full", "--conductor"), ("--simple", "--conductor")):
            self._launch(*flags, ok=False)

    def test_concurrent_fresh_installs_create_one_valid_config(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            outputs = list(pool.map(lambda _: self._launch(), range(2)))
        self.assertEqual(len(outputs), 2)
        cfg = json.loads(self.config.read_text(encoding="utf-8"))
        self.assertEqual(cfg["stack"]["mode"], "full")

    def test_rollback_rest_all_escalates_open_questions(self):
        cfg_file = self.home / "rollback-cfg.json"
        cfg_file.write_text(json.dumps({
            "taskboard": {"enabled": True},
            "project_rooms": {"enabled": True},
        }), encoding="utf-8")
        with mock.patch.dict(os.environ, {
            "HOME": str(self.home),
            "ROOMDECK_STATE_DIR": str(self.state),
            "ROOMDECK_CONFIG": str(cfg_file),
            "ROOMDECK_BOARD_DB": str(self.state / "board.sqlite3"),
        }):
            proj = board_store.create_project("Rollback Demo", work_dir=str(self.home))
            project_rooms.submit_question(
                proj["id"], job_key="job-rb", source_room="room-1",
                session_ref="ref-rb", text="Still open before downgrade", wake_room=False,
            )
            with project_rooms._locked("rooms"):
                recs = project_rooms._read_records_unlocked()
                recs[proj["id"]] = {"project_id": proj["id"], "client": "claude"}
                project_rooms._save_records_unlocked(recs)
            res = project_rooms.rest(all_projects=True)
            self.assertEqual(res["escalated"], 1)
            self.assertEqual(len(project_rooms.open_questions(proj["id"])), 0)
            self.assertEqual(len(ask_store.read_raw_asks()), 1)


if __name__ == "__main__":
    unittest.main()
