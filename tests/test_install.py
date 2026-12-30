import concurrent.futures
import http.client
import json
import os
import shutil
import socket
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class LaunchTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.source = self.home / "download with spaces"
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
        self.socket = self.state / "rooms.sock"
        self.config = self.home / "settings.json"
        self.config.write_text('{"commands":[]}\n')
        tools = self.home / "bin"
        tools.mkdir()
        for name in ("tmux", "python3", "bash", "sh", "dirname"):
            (tools / name).symlink_to(shutil.which(name))
        self.env = dict(HOME=str(self.home), SHELL="/bin/sh", PATH=str(tools),
                        ROOMDECK_CONFIG=str(self.config), ROOMDECK_STATE=str(self.state),
                        ROOMDECK_PORT=str(self.port), TERM="xterm")
        self.current = self.home / ".local/share/roomdeck/current"
        self.addCleanup(self.cleanup_servers)

    def cleanup_servers(self):
        for name in ("web.sock", "rooms.sock"):
            subprocess.run(["tmux", "-S", str(self.state / name), "kill-server"], capture_output=True)

    def launch(self, *args, ok=True, source=None, env=None):
        run = subprocess.run(["/bin/sh", "launch.sh", *args], cwd=source or self.source,
                             env=env or self.env, text=True, capture_output=True, timeout=35)
        self.assertEqual(run.returncode == 0, ok, run.stdout + run.stderr)
        return run.stdout + run.stderr

    def api(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            conn.request("GET", "/api/rooms")
            response = conn.getresponse()
            self.assertEqual(response.status, 200)
            return json.load(response)
        finally:
            conn.close()

    def test_install_relaunch_update_and_rollback(self):
        self.launch()
        initial = self.api()
        self.assertEqual(initial["clients"], ["shell"])
        self.assertEqual([r["name"] for r in initial["rooms"]], ["main"])
        old = self.current.resolve()
        self.launch(source=self.current)
        self.assertEqual(initial["buildId"], self.api()["buildId"])
        app = self.source / "roomdeck/server.py"
        with app.open("a") as stream:
            stream.write("\n# Test build\n")
        (self.home / "bin/codex").symlink_to(shutil.which("true"))
        self.launch()
        updated = self.api()
        self.assertNotEqual(updated["buildId"], initial["buildId"])
        self.assertEqual(updated["clients"], ["codex", "shell"])
        self.assertNotEqual(self.current.resolve(), old)
        self.assertEqual(updated["rooms"], initial["rooms"])
        good = self.current.resolve()
        app.write_text('raise RuntimeError("simulated startup failure")\n')
        self.launch(ok=False)
        self.assertEqual(self.current.resolve(), good)
        self.assertEqual(self.api()["rooms"], initial["rooms"])
        self.assertEqual(self.config.read_bytes(), b'{"commands":[]}\n')
        self.launch("--stop", source=self.current)
        self.launch(source=self.current)
        self.assertEqual(self.api()["rooms"], initial["rooms"])

    def test_concurrent_launch_and_incomplete_installed_copy(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            outputs = list(pool.map(lambda _: self.launch(), range(2)))
        self.assertEqual(sum("already running" in out for out in outputs), 1)
        initial = self.api()
        old = self.current.resolve()
        (self.current / "roomdeck/static/themes.js").unlink()
        self.launch()
        self.assertNotEqual(self.current.resolve(), old)
        self.assertTrue((self.current / "roomdeck/static/themes.js").is_file())
        self.assertEqual(self.api()["rooms"], initial["rooms"])

    def test_incompatible_settings_leave_existing_server_intact(self):
        self.launch()
        original = self.api()
        self.config.write_text('{"site":{"origins":[]}}')
        self.assertIn(str(self.config), self.launch(ok=False))
        self.assertEqual(original["buildId"], self.api()["buildId"])
        self.assertEqual(self.config.read_text(), '{"site":{"origins":[]}}')

    def test_existing_versioned_python_with_no_python3_command(self):
        tools = self.home / "bin"
        versioned = tools / "my python"
        (tools / "python3").rename(versioned)
        self.assertIn("Python 3.10", self.launch(ok=False))
        self.launch(env=dict(self.env, ROOMDECK_PYTHON=str(versioned)))
        self.assertEqual(self.api()["clients"], ["shell"])

    def test_prerequisite_and_unrelated_listener(self):
        (self.home / "bin/tmux").unlink()
        self.assertIn("tmux", self.launch(ok=False))
        (self.home / "bin/tmux").symlink_to(shutil.which("tmux"))
        with socket.socket() as other:
            other.bind(("127.0.0.1", self.port))
            other.listen()
            self.assertIn(str(self.port), self.launch(ok=False))
            self.assertFalse(self.current.exists())
            with socket.create_connection(other.getsockname(), timeout=2):
                client, _ = other.accept()
                client.close()
