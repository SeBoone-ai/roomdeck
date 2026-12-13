import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from roomdeck import hooks, room  # noqa: E402

APPROVAL_SCRIPT = "printf ' Do you want to proceed?\\n ❯ 1. Yes\\n   2. No\\n'; sleep 60"


def wait_for(predicate, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(0.1)
    return predicate()


class RoomTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        config = base / "config.json"
        config.write_text(json.dumps({"rooms": {"clients": {
            "idle": ["bash", "-c", "printf 'thinking about it\\n'; sleep 60"],
            "quick": ["true"],
            "asks": ["bash", "-c", APPROVAL_SCRIPT],
        }}}))
        self.env = mock.patch.dict(os.environ, {
            "ROOMDECK_TMUX_SOCKET": str(base / "tmux.sock"),
            "ROOMDECK_STATE": str(base / "state"),
            "ROOMDECK_CONFIG": str(config),
        })
        self.env.start()
        os.environ.pop("TMUX", None)
        os.environ.pop("TMUX_PANE", None)
        self.home = str(base)

    def tearDown(self):
        for row in room.sessions():
            room.tmux("kill-session", "-t", f"={row['name']}")
        self.env.stop()
        self.tmp.cleanup()

    def test_open_takes_smallest_free_work_room_and_main_is_fixed(self):
        self.assertEqual(room.open_room("idle", self.home), "room-1")
        self.assertEqual(room.open_room("idle", self.home), "room-2")
        self.assertEqual(room.open_room("shell", self.home, role="main"), "main")
        with self.assertRaises(room.RoomError) as caught:
            room.open_room("shell", self.home, role="main")
        self.assertEqual(caught.exception.code, room.EXIT_UNAVAILABLE)
        room.close_room("room-1", force=True)
        self.assertEqual(room.open_room("idle", self.home), "room-1")

    def test_open_records_client_folder_label_and_parent(self):
        parent = room.open_room("shell", self.home)
        pane = room.tmux("display-message", "-p", "-t", f"={parent}:", "#{pane_id}").stdout.strip()
        socket = os.environ["ROOMDECK_TMUX_SOCKET"]
        with mock.patch.dict(os.environ, {"TMUX": f"{socket},1,0", "TMUX_PANE": pane}):
            child = room.open_room("idle", self.home, name="  summary" + "x" * 80 + "  ")
        settled = lambda: os.path.realpath(next(r["cwd"] for r in room.sessions() if r["name"] == child)) == os.path.realpath(self.home)
        self.assertTrue(wait_for(settled))
        row = next(r for r in room.sessions() if r["name"] == child)
        self.assertEqual(row["parent"], parent)
        self.assertEqual(row["label"], ("summary" + "x" * 80)[:60])
        self.assertEqual(os.path.realpath(row["cwd"]), os.path.realpath(self.home))
        self.assertEqual(room.kind_of(child), "idle")

    def test_open_refuses_bad_input_before_starting_anything(self):
        for client, folder in (("nope", self.home), ("idle", "relative/path"), ("idle", "/no/such/dir")):
            with self.assertRaises(room.RoomError) as caught:
                room.open_room(client, folder)
            self.assertEqual(caught.exception.code, room.EXIT_INVALID)
        self.assertEqual(room.sessions(), [])

    def test_first_request_is_passed_only_to_supported_interactive_clients(self):
        with mock.patch.object(room.shutil, "which", return_value="/bin/client"), mock.patch.object(room, "_open_room", return_value="room-1") as opened:
            text = "--help\nplace by the station"
            room.open_task("codex", text)
            client, argv, directory, label, role = opened.call_args.args
            self.assertEqual((client, argv, label, role), ("codex", ["codex"], "", None))
            self.assertEqual(opened.call_args.kwargs["draft"], text)
            self.assertTrue(Path(directory).is_dir())
            self.assertNotEqual(Path(directory), Path.home())
            for client, prompt in (("shell", text), ("quick", text), ("codex", " "), ("codex", "x\x00y")):
                with self.assertRaises(room.RoomError):
                    room.open_task(client, prompt)
            self.assertEqual(opened.call_count, 1)

    def test_private_drafts_folders_and_reused_room_number(self):
        folder = Path(self.tmp.name)
        (folder / "codex").symlink_to("/bin/cat")
        text = "日本語\n'quoted';"
        with mock.patch.dict(os.environ, {"PATH": str(folder) + os.pathsep + os.environ["PATH"]}):
            name = room.open_task("codex", text)
            row = room.sessions()[0]
            target = room.input_target(name, row["id"])
            self.assertEqual(row["label"], "Task 1")
            self.assertEqual(room.tmux("show-buffer", "-b", "draft-" + row["id"]).stdout, text)
            room.set_label(name, "quoted '#;")
            self.assertEqual(room.sessions()[0]["label"], "quoted '#;")
            second = room.open_task("codex", "next")
            paths = [room.tmux("display-message", "-p", "-t", "="+n+":", "#{session_path}").stdout for n in (name, second)]
            self.assertNotEqual(*paths)
            room.close_room(name, force=True, identity=row["id"])
            self.assertEqual(room.open_task("codex", directory=self.home), name)
            with self.assertRaises(room.RoomError):
                room.input_target(name, row["id"])
            with self.assertRaises(room.RoomError):
                target.run("display-message", "-p", "fixture")
            self.assertNotIn("draft-" + row["id"], room.tmux("list-buffers", "-F", "#{buffer_name}").stdout)

    def test_finished_guided_task_retains_output_without_opening_a_shell(self):
        folder = Path(self.tmp.name)
        binary = folder / "codex"
        binary.write_text("#!/bin/sh\nprintf 'test client has ended\\n'\n")
        binary.chmod(0o700)
        with mock.patch.dict(os.environ, {"PATH": str(folder) + os.pathsep + os.environ["PATH"]}):
            name = room.open_task("codex", "First question")
            self.assertTrue(wait_for(lambda: room.pane_facts(name)["dead"]))
            self.assertEqual(room.classify(name), "ended")
            self.assertIn("test client has ended", room.tmux("capture-pane", "-p", "-S", "-", "-t", f"={name}:").stdout)

    def test_classify_reads_the_four_states(self):
        idle = room.open_room("idle", self.home)
        ended = room.open_room("quick", self.home)
        shell = room.open_room("shell", self.home)
        hooks.record_event(idle, "claude", "PermissionRequest", {"tool_name": "Bash", "tool_input": {"command": "ls"}})
        self.assertEqual(room.classify(idle), "approval")
        hooks.record_event(idle, "claude", "PostToolUse", {})
        self.assertEqual(room.classify(idle), "working")
        hooks.record_event(idle, "claude", "Stop", {})
        self.assertEqual(room.classify(idle), "input")
        self.assertEqual(room.classify(shell), "input")
        self.assertTrue(wait_for(lambda: room.classify(ended) == "ended"))

    def test_classify_from_log_and_hook_states(self):
        facts = {"dead": False, "command": "codex", "started": "1", "exit": ""}
        self.assertEqual(
            room.classify_from("room-1", facts=facts, kind="codex", status={"bound": True, "open_turn": False}, check=False),
            "input",
        )
        self.assertEqual(
            room.classify_from("room-1", facts=facts, kind="codex", status={"bound": True, "open_turn": True}, check=False),
            "working",
        )
        self.assertEqual(
            room.classify_from(
                "room-1",
                facts=facts,
                kind="claude",
                status={"bound": True, "open_turn": True, "pending_action": {"kind": "plan_approval", "id": "p1"}},
                check=False,
            ),
            "approval",
        )
        self.assertEqual(
            room.classify_from("room-1", facts=dict(facts, dead=True, exit="127"), kind="codex", status={}, check=False),
            "failed",
        )
        self.assertEqual(
            room.classify_from("room-1", facts=dict(facts, started="1", exit="0"), kind="shell", status={}, check=False),
            "ended",
        )

    def test_close_needs_closing_mark_or_force_and_archives_inbox(self):
        name = room.open_room("idle", self.home)
        with self.assertRaises(room.RoomError) as caught:
            room.close_room(name)
        self.assertEqual(caught.exception.code, room.EXIT_REFUSED)
        inbox = room.state_dir() / "inbox" / name
        inbox.mkdir(parents=True)
        (inbox / "001-ASSIGN.txt").write_text("hello")
        room.tmux("set-option", "-t", f"={name}:", "@room_close_ok", "1")
        room.close_room(name)
        self.assertNotIn(name, [r["name"] for r in room.sessions()])
        archived = list((room.state_dir() / "archive").glob(f"{name}-*/001-ASSIGN.txt"))
        self.assertEqual(len(archived), 1)

    def test_names_are_checked_before_tmux_is_called(self):
        with mock.patch.object(room, "tmux") as fake:
            for bad in ("room-0", "room-100", "room-1;ls", "=main", "../x", "", "lane10", "room-01"):
                with self.assertRaises(room.RoomError):
                    room.close_room(bad)
            with self.assertRaises(room.RoomError):
                room.classify("a b")
        fake.assert_not_called()

    def test_cli_open_ls_and_close(self):
        root = str(Path(room.__file__).resolve().parents[1])
        opened = subprocess.run(
            [sys.executable, "-m", "roomdeck.room", "open", "idle", "--dir", self.home, "--detach", "--name", "draft"],
            cwd=root,
            capture_output=True,
            text=True,
        )
        self.assertEqual(opened.returncode, 0, opened.stderr)
        self.assertEqual(opened.stdout.strip().splitlines()[-1], "room-1")
        listed = subprocess.run([sys.executable, "-m", "roomdeck.room", "ls"], cwd=root, capture_output=True, text=True)
        self.assertEqual(listed.stdout.split("\t")[0], "room-1")
        self.assertIn("draft", listed.stdout)
        refused = subprocess.run([sys.executable, "-m", "roomdeck.room", "close", "room-1"], cwd=root, capture_output=True, text=True)
        self.assertEqual(refused.returncode, room.EXIT_REFUSED)


if __name__ == "__main__":
    unittest.main()
