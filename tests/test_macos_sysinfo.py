"""Tests for OS-portable process/metric/opener helpers in roomdeck.sysinfo."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from roomdeck import chat, room, server, sysinfo  # noqa: E402


class MacOSSysinfoTest(unittest.TestCase):
    def setUp(self):
        sysinfo.clear_open_files_cache()

    def tearDown(self):
        sysinfo.clear_open_files_cache()

    def test_api_rooms_returns_200_without_proc(self):
        with tempfile.TemporaryDirectory() as tmp:
            sock = Path(tmp) / "tmux.sock"
            missing_proc = Path(tmp) / "no-such-proc"
            env = {
                "ROOMDECK_TMUX_SOCKET": str(sock),
                "ROOMDECK_STATE": str(Path(tmp) / "state"),
            }
            with mock.patch.dict(os.environ, env), \
                 mock.patch.object(sysinfo, "PROC_ROOT", missing_proc), \
                 mock.patch.object(sysinfo, "_ps_children_map", return_value={}), \
                 mock.patch.object(sysinfo, "_lsof_open_files", return_value=()):
                os.environ.pop("TMUX", None)
                room.tmux("new-session", "-d", "-s", "room-1", "-x", "80", "-y", "24", "sleep 60")
                httpd = server.DeckHTTPServer(("127.0.0.1", 0), server.Handler)
                port = httpd.server_address[1]
                thread = threading.Thread(target=httpd.serve_forever, daemon=True)
                thread.start()
                try:
                    req = urllib.request.Request(
                        f"http://127.0.0.1:{port}/api/rooms",
                        headers={"Host": f"127.0.0.1:{port}"},
                    )
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        self.assertEqual(resp.status, 200)
                        body = json.loads(resp.read().decode("utf-8"))
                    names = [item["name"] for item in body.get("rooms", [])]
                    self.assertIn("room-1", names)
                finally:
                    httpd.shutdown()
                    httpd.server_close()
                    room.tmux("kill-session", "-t", "=room-1")

    def test_descendants_uses_ps_when_proc_absent(self):
        ps_output = "  100   1\n  200 100\n  300 200\n  400 100\n  500 999\n"
        res = subprocess.CompletedProcess(["ps"], 0, stdout=ps_output, stderr="")
        with mock.patch.object(sysinfo, "PROC_ROOT", Path("/nonexistent-proc")), \
             mock.patch.object(sysinfo.subprocess, "run", return_value=res) as run_mock:
            pids = chat.descendants(100)
        self.assertEqual(sorted(pids), [100, 200, 300, 400])
        run_mock.assert_called_once()
        self.assertEqual(run_mock.call_args.args[0], ["ps", "-axo", "pid=,ppid="])

    def test_open_files_uses_lsof_with_ttl_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            conv_id = "11111111-1111-1111-1111-111111111111"
            pres = home / "presence" / f"{conv_id}.lock"
            lsof_output = f"p101\nf3\nn{pres}\nf4\nn/dev/null\nf5\nnlocalhost:8080\np102\nf7\nn{pres}\n"
            res = subprocess.CompletedProcess(["lsof"], 1, stdout=lsof_output, stderr="")
            with mock.patch.object(sysinfo, "PROC_ROOT", Path("/nonexistent-proc")), \
                 mock.patch.object(sysinfo.subprocess, "run", return_value=res) as run_mock, \
                 mock.patch.object(sysinfo.time, "monotonic", side_effect=[10.0, 10.5, 13.0]):
                first = chat.open_conversations([102, 101], home)
                second = chat.open_conversations([101, 102], home)
                third = chat.open_conversations([101, 102], home)
            self.assertEqual(first, {conv_id})
            self.assertEqual(second, {conv_id})
            self.assertEqual(third, {conv_id})
            self.assertEqual(run_mock.call_count, 2)
            self.assertEqual(run_mock.call_args.args[0], ["lsof", "-n", "-P", "-Fn", "-p", "101,102"])

    def test_pid_alive_uses_os_kill_signal_zero(self):
        self.assertFalse(sysinfo.pid_alive(0))
        self.assertFalse(sysinfo.pid_alive(-5))
        with mock.patch.object(sysinfo.os, "kill", return_value=None):
            self.assertTrue(sysinfo.pid_alive(123))
        with mock.patch.object(sysinfo.os, "kill", side_effect=PermissionError):
            self.assertTrue(sysinfo.pid_alive(123))
        with mock.patch.object(sysinfo.os, "kill", side_effect=ProcessLookupError):
            self.assertFalse(sysinfo.pid_alive(123))

    def test_darwin_cpu_and_memory_percent(self):
        vm_output = (
            "Mach Virtual Memory Statistics: (page size of 16384 bytes)\n"
            "Pages free:                               10000.\n"
            "Pages active:                            200000.\n"
            "Pages wired down:                        100000.\n"
            "Pages occupied by compressor:             50000.\n"
        )
        # 350000 * 16384 = 5,734,400,000 bytes; total = 16 GiB (17,179,869,184) -> ~33%
        responses = {
            ("sysctl", "-n", "hw.ncpu"): "8\n",
            ("ps", "-A", "-o", "%cpu="): "120.5\n39.5\n0.0\n",
            ("sysctl", "-n", "hw.memsize"): "17179869184\n",
            ("vm_stat",): vm_output,
        }

        def fake_run_text(cmd, timeout=2.0):
            return responses.get(tuple(cmd))

        with mock.patch.object(sysinfo, "PROC_ROOT", Path("/nonexistent-proc")), \
             mock.patch.object(sysinfo.sys, "platform", "darwin"), \
             mock.patch.object(sysinfo, "_run_text", side_effect=fake_run_text):
            self.assertEqual(sysinfo.cpu_percent(), 20)
            self.assertEqual(sysinfo.memory_percent(), 33)

        with mock.patch.object(sysinfo, "PROC_ROOT", Path("/nonexistent-proc")), \
             mock.patch.object(sysinfo.sys, "platform", "darwin"), \
             mock.patch.object(sysinfo, "_run_text", return_value=None):
            self.assertIsNone(sysinfo.cpu_percent())
            self.assertIsNone(sysinfo.memory_percent())

    def test_open_file_command_macos_reveals_launchable_types(self):
        with mock.patch.object(sysinfo.sys, "platform", "darwin"), \
             mock.patch.object(sysinfo.os.path, "isfile", return_value=True):
            self.assertEqual(
                sysinfo.open_file_command("/Users/alice/notes.md"),
                ["/usr/bin/open", "/Users/alice/notes.md"],
            )
            for ext in (".app", ".command", ".tool", ".terminal", ".workflow", ".pkg", ".dmg"):
                path = f"/Users/alice/item{ext}"
                self.assertEqual(
                    sysinfo.open_file_command(path),
                    ["/usr/bin/open", "-R", path],
                )


if __name__ == "__main__":
    unittest.main()
