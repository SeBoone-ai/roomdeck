import http.client
import json
import os
import shutil
import socket
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import install  # noqa: E402
from roomdeck import room  # noqa: E402


class ConductorModePackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.state = self.base / "state"
        self.env = dict(
            os.environ,
            HOME=str(self.base / "home"),
            ROOMDECK_STATE=str(self.state),
            ROOMDECK_HOOK_DIR=str(self.state / "hooks"),
            ROOMDECK_ASKS_PATH=str(self.state / "asks.json"),
            ROOMDECK_CONFIG=str(self.base / "config.json"),
            ROOMDECK_TMUX_SOCKET=str(self.state / "rooms.sock"),
        )
        Path(self.env["HOME"]).mkdir(parents=True, exist_ok=True)
        Path(self.env["ROOMDECK_CONFIG"]).write_text('{"commands":[]}\n', encoding="utf-8")
        self.addCleanup(self.cleanup_tmux)

    def tearDown(self):
        self.tmp.cleanup()

    def cleanup_tmux(self):
        for sock in ("web.sock", "rooms.sock"):
            subprocess.run(["tmux", "-S", str(self.state / sock), "kill-server"], capture_output=True)

    def run_bin(self, name, *args, cwd="/tmp", ok=True):
        proc = subprocess.run(
            [str(ROOT / "bin" / name), *args],
            cwd=cwd,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(proc.returncode == 0, ok, proc.stdout + proc.stderr)
        return proc

    def test_install_files_and_skills_integrity(self):
        self.assertIn("bin/roomdeck-topics", install.FILES)
        self.assertIn("bin/roomdeck-room", install.FILES)
        for rel in install.FILES:
            path = ROOT / rel
            self.assertTrue(path.is_file(), f"missing install file: {rel}")
            if rel.startswith("bin/"):
                self.assertTrue(os.access(path, os.X_OK), f"not executable: {rel}")

        fake_home = self.base / "skill_home"
        (fake_home / ".claude").mkdir(parents=True)
        existing = fake_home / ".agents" / "skills" / "roomdeck-talk" / "SKILL.md"
        existing.parent.mkdir(parents=True)
        existing.write_text("custom talk\n", encoding="utf-8")

        broken_link = fake_home / ".claude" / "skills" / "roomdeck-worker" / "SKILL.md"
        broken_link.parent.mkdir(parents=True)
        broken_link.symlink_to(fake_home / "nonexistent-target")

        installed = install.install_skills(home=fake_home)
        self.assertEqual(existing.read_text(encoding="utf-8"), "custom talk\n")
        self.assertTrue(broken_link.is_symlink())
        self.assertNotIn(str(existing), installed)
        self.assertNotIn(str(broken_link), installed)
        self.assertTrue((fake_home / ".agents" / "skills" / "roomdeck-conductor" / "SKILL.md").is_file())
        self.assertTrue((fake_home / ".claude" / "skills" / "roomdeck-conductor" / "SKILL.md").is_file())

    def test_install_skills_upgrades_unmodified_prior_stub(self):
        fake_home = self.base / "upgrade_home"
        (fake_home / ".claude").mkdir(parents=True)
        for root_dir in (fake_home / ".agents" / "skills", fake_home / ".claude" / "skills"):
            old_stub = root_dir / "roomdeck-talk" / "SKILL.md"
            old_stub.parent.mkdir(parents=True)
            old_bytes = subprocess.check_output(
                ["git", "-C", str(ROOT), "show", "origin/main:skills/roomdeck-talk/SKILL.md"]
            )
            old_stub.write_bytes(old_bytes)

        custom = fake_home / ".agents" / "skills" / "roomdeck-conductor" / "SKILL.md"
        custom.parent.mkdir(parents=True)
        custom.write_text("user edited conductor\n", encoding="utf-8")

        installed = install.install_skills(home=fake_home)
        new_talk = (ROOT / "skills" / "roomdeck-talk" / "SKILL.md").read_text(encoding="utf-8")
        self.assertEqual((fake_home / ".agents" / "skills" / "roomdeck-talk" / "SKILL.md").read_text(encoding="utf-8"), new_talk)
        self.assertEqual((fake_home / ".claude" / "skills" / "roomdeck-talk" / "SKILL.md").read_text(encoding="utf-8"), new_talk)
        self.assertIn(str(fake_home / ".agents" / "skills" / "roomdeck-talk" / "SKILL.md"), installed)
        self.assertIn(str(fake_home / ".claude" / "skills" / "roomdeck-talk" / "SKILL.md"), installed)
        self.assertEqual(custom.read_text(encoding="utf-8"), "user edited conductor\n")
        self.assertNotIn(str(custom), installed)

    def test_any_cwd_wrappers_and_end_to_end_topics_flow(self):
        self.run_bin("roomdeck-room", "--help", cwd="/tmp")
        self.run_bin("roomdeck-topics", "--help", cwd="/tmp")
        self.run_bin("roomdeck-ask", "--help", cwd="/tmp")

        pass_proc = self.run_bin(
            "roomdeck-topics",
            "direct-pass",
            "--why", "Ship pack",
            "--ctx", "Repo clean",
            "--out", "report.md",
            "--done", "All tests pass",
            cwd="/tmp",
        )
        first_line = pass_proc.stdout.strip().splitlines()[0]
        self.assertTrue(first_line.startswith("PASS t-"), first_line)
        ticket_id = first_line.split()[1]

        acc_proc = self.run_bin("roomdeck-topics", "accept", ticket_id, cwd="/tmp")
        self.assertIn(f"ACK {ticket_id} accepted", acc_proc.stdout)

        self.run_bin("roomdeck-topics", "route", "task-e2e", "report.md", "room-1", "--label", "Pack", cwd="/tmp")

        with mock.patch.dict(os.environ, self.env), mock.patch.object(
            room, "tmux", return_value=subprocess.CompletedProcess(["tmux"], 0, "", "")
        ):
            room.check_session("room-1")

        # Run report ACK and RPT from /tmp against real state dir
        ack_proc = self.run_bin("roomdeck-topics", "report", "room-1", "ACK", "task-e2e", "started task-e2e", cwd="/tmp")
        self.assertEqual(ack_proc.returncode, 0)

        prop_path = self.base / "proposal.json"
        prop_path.write_text(json.dumps({
            "conclusion": "Pack verified",
            "recommend_title": "Review diff",
            "recommend_brief": "Inspect final diff before merge",
            "artifact": "report.md",
        }), encoding="utf-8")
        self.run_bin(
            "roomdeck-topics", "report", "room-1", "RPT", "task-e2e",
            "done art=report.md", "--proposal-json", str(prop_path),
            cwd="/tmp",
        )

        ov_proc = self.run_bin("roomdeck-topics", "overview", "--json", cwd="/tmp")
        ov = json.loads(ov_proc.stdout)
        self.assertIn("task-e2e", ov["active_jobs"])
        self.assertEqual(len(ov["reports"]), 2)
        self.assertEqual(len(ov["proposals"]), 1)

        self.run_bin("roomdeck-topics", "release", "room-1", "task-e2e", cwd="/tmp")
        self.run_bin("roomdeck-topics", "card", "--auto", cwd="/tmp")
        ov_after = json.loads(self.run_bin("roomdeck-topics", "overview", "--json", cwd="/tmp").stdout)
        self.assertEqual(ov_after["active_jobs"], {})
        self.assertNotIn("room-1 Pack", ov_after["card"]["active"])

    def test_conductor_bootstrap_opt_in(self):
        source = self.base / "src"
        source.mkdir()
        for name in ("launch.sh", "launch.ps1", "install.py"):
            shutil.copy2(ROOT / name, source / name)
        for sub in ("roomdeck", "bin", "skills"):
            shutil.copytree(ROOT / sub, source / sub)

        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]

        tools = self.base / "tools"
        tools.mkdir()
        for name in ("tmux", "python3", "bash", "sh", "dirname"):
            (tools / name).symlink_to(shutil.which(name))

        launch_env = dict(
            HOME=self.env["HOME"],
            SHELL="/bin/sh",
            PATH=str(tools),
            ROOMDECK_CONFIG=self.env["ROOMDECK_CONFIG"],
            ROOMDECK_STATE=str(self.state),
            ROOMDECK_PORT=str(port),
            TERM="xterm",
        )

        proc = subprocess.run(
            ["/bin/sh", "launch.sh", "--conductor", "--client", "shell"],
            cwd=source,
            env=launch_env,
            capture_output=True,
            text=True,
            timeout=35,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("Conductor Mode rooms ready: main, conductor", proc.stdout)

        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
        try:
            conn.request("GET", "/api/rooms")
            res = conn.getresponse()
            self.assertEqual(res.status, 200)
            payload = json.load(res)
        finally:
            conn.close()

        self.assertTrue(payload["conductor"])
        names = [r["name"] for r in payload["rooms"]]
        self.assertIn("main", names)
        self.assertIn("conductor", names)
        self.assertTrue((self.state / "status.md").is_file())


if __name__ == "__main__":
    unittest.main()
