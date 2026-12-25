import json
import os
import pathlib
import subprocess
import tempfile
import unittest
from unittest import mock

from roomdeck import conductor_step, idle_handover, room, topics


class IdleHandoverTests(unittest.TestCase):
    def test_disabled_by_default_and_respects_kill_switch(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "state"
            cfg = pathlib.Path(tmp) / "config.json"
            cfg.write_text(json.dumps({}), encoding="utf-8")
            with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state), "ROOMDECK_CONFIG": str(cfg)}):
                self.assertFalse(idle_handover.is_enabled())
                self.assertEqual(idle_handover.run_pass([])["status"], "disabled")

                cfg.write_text(
                    json.dumps({"conductor": {"idle_handover_close": {"enabled": True, "idle_minutes": 30}}}),
                    encoding="utf-8",
                )
                self.assertTrue(idle_handover.is_enabled())
                self.assertEqual(idle_handover.idle_seconds(), 1800)

                state.mkdir(parents=True, exist_ok=True)
                (state / idle_handover.KILL_SWITCH_FILENAME).write_text("off\n", encoding="utf-8")
                self.assertFalse(idle_handover.is_enabled())

    def test_requests_handover_closes_real_room_surfaces_hold_and_resumes_in_new_room(self):
        with tempfile.TemporaryDirectory() as tmp:
            td = pathlib.Path(tmp)
            state = td / "state"
            sock = state / "idle.sock"
            work = td / "work"
            work.mkdir()
            state.mkdir(parents=True, mode=0o700)
            cfg = td / "config.json"
            cfg.write_text(
                json.dumps({"conductor": {"idle_handover_close": {"enabled": True, "idle_minutes": 30, "answer_minutes": 15}}}),
                encoding="utf-8",
            )
            env = {"ROOMDECK_STATE": str(state), "ROOMDECK_CONFIG": str(cfg), "ROOMDECK_TMUX_SOCKET": str(sock)}
            with mock.patch.dict(os.environ, env):
                try:
                    # Open a real room-1 on throwaway tmux socket.
                    opened = room.open_room("shell", work, name="parked-job")
                    self.assertEqual(opened, "room-1")
                    row = next(r for r in room.sessions() if r["name"] == "room-1")
                    topics.route("t-park1", "report.md", "room-1")
                    rdir = topics.folder() / "reports"
                    rdir.mkdir(parents=True, exist_ok=True)
                    (rdir / "t-park1-RPT.json").write_text(
                        json.dumps({
                            "room": "room-1",
                            "kind": "RPT",
                            "key": "t-park1",
                            "summary": "park art=/tmp/report.md ruling=review-needed close=keep",
                            "ts": "2026-12-25T05:00:00Z",
                        }),
                        encoding="utf-8",
                    )

                    rooms_list = [
                        {"name": "room-1", "room": True, "state": "standby", "open_turn": False, "pending_action": None, "id": row["id"], "idle_s": 2000.0},
                    ]
                    sent = []

                    with mock.patch.object(conductor_step, "deliver_to_room", side_effect=lambda t, txt: (sent.append((t, txt)) or True)):
                        # Pass 1: quiet >= 30m -> requests HANDOVER, does not close yet.
                        r1 = idle_handover.run_pass(rooms_list, now=5000.0)
                        self.assertEqual(r1["status"], "ok")
                        self.assertEqual(r1["requested"], ["t-park1"])
                        self.assertEqual(r1["closed"], [])
                        self.assertIn("HANDOVER t-park1", sent[0][1])

                        # Worker writes the handover file.
                        hpath = idle_handover.handover_path("t-park1")
                        hpath.parent.mkdir(parents=True, exist_ok=True)
                        hpath.write_text("# Handover\nWaiting on review.\n", encoding="utf-8")

                        # Pass 2: REAL tmux close executes, then job is held & conductor notified!
                        r2 = idle_handover.run_pass(rooms_list, now=5060.0)
                        self.assertEqual(r2["closed"], ["room-1"])

                    # Real tmux session room-1 is actually gone!
                    self.assertEqual([r for r in room.sessions() if r["name"] == "room-1"], [])

                    # Conductor was notified that room-1 slept.
                    self.assertTrue(any(t == "conductor" and "t-park1" in txt and str(hpath) in txt for t, txt in sent))

                    # Held job is visible in overview() and status.md!
                    ov = topics.overview()
                    self.assertIn("t-park1", ov["held_jobs"])
                    self.assertEqual(ov["held_jobs"]["t-park1"]["handover_path"], str(hpath))
                    status_md = (state / "status.md").read_text(encoding="utf-8")
                    self.assertIn("hold", status_md)
                    self.assertIn(str(hpath), status_md)

                    # Held job CAN be resumed in a fresh room-5 via topics.route()!
                    resumed_key, resumed_room = topics.route("t-park1", "report.md", "room-5")
                    self.assertEqual((resumed_key, resumed_room), ("t-park1", "room-5"))
                    ov_after = topics.overview()
                    self.assertIn("t-park1", ov_after["active_jobs"])
                    self.assertNotIn("t-park1", ov_after["held_jobs"])
                    self.assertEqual(ov_after["active_jobs"]["t-park1"]["room"], "room-5")
                    self.assertIn(str(hpath), idle_handover.resume_brief("t-park1"))
                finally:
                    subprocess.run(["tmux", "-S", str(sock), "kill-server"], capture_output=True)

    def test_close_failure_does_not_mark_job_held(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "state"
            cfg = pathlib.Path(tmp) / "config.json"
            cfg.write_text(
                json.dumps({"conductor": {"idle_handover_close": {"enabled": True, "idle_minutes": 30, "answer_minutes": 15}}}),
                encoding="utf-8",
            )
            with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state), "ROOMDECK_CONFIG": str(cfg)}):
                topics.route("t-failclose", "out.md", "room-2")
                rdir = topics.folder() / "reports"
                rdir.mkdir(parents=True, exist_ok=True)
                (rdir / "t-failclose-RPT.json").write_text(
                    json.dumps({"room": "room-2", "kind": "RPT", "key": "t-failclose", "summary": "park close=keep", "ts": "2026-12-25T05:00:00Z"}),
                    encoding="utf-8",
                )
                rooms_list = [
                    {"name": "room-2", "room": True, "state": "standby", "open_turn": False, "pending_action": None, "id": "id-2", "idle_s": 2100.0},
                ]
                with (
                    mock.patch.object(conductor_step, "deliver_to_room", return_value=True),
                    mock.patch.object(conductor_step, "_safe_close_work_room", side_effect=RuntimeError("tmux failed")),
                ):
                    idle_handover.run_pass(rooms_list, now=1000.0)
                    r = idle_handover.run_pass(rooms_list, now=2000.0)
                self.assertEqual(r["closed"], [])
                traffic = json.loads((topics.folder() / "traffic").read_text(encoding="utf-8"))
                self.assertFalse(traffic["t-failclose"].get("released"))
                self.assertNotEqual(traffic["t-failclose"].get("state"), "hold")

    def test_unanswered_handover_writes_fallback_and_closes_after_timeout(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "state"
            cfg = pathlib.Path(tmp) / "config.json"
            cfg.write_text(
                json.dumps({"conductor": {"idle_handover_close": {"enabled": True, "idle_minutes": 30, "answer_minutes": 15}}}),
                encoding="utf-8",
            )
            with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state), "ROOMDECK_CONFIG": str(cfg)}):
                topics.route("t-silent", "out.md", "room-2")
                rdir = topics.folder() / "reports"
                rdir.mkdir(parents=True, exist_ok=True)
                (rdir / "t-silent-RPT.json").write_text(
                    json.dumps({
                        "room": "room-2",
                        "kind": "RPT",
                        "key": "t-silent",
                        "summary": "park art=/tmp/out.md ruling=waiting close=keep",
                        "ts": "2026-12-25T05:00:00Z",
                    }),
                    encoding="utf-8",
                )
                rooms_list = [
                    {"name": "room-2", "room": True, "state": "standby", "open_turn": False, "pending_action": None, "id": "id-2", "idle_s": 2100.0},
                ]
                closed = []
                with (
                    mock.patch.object(conductor_step, "deliver_to_room", return_value=True),
                    mock.patch.object(conductor_step, "_safe_close_work_room", side_effect=lambda t, **_kw: closed.append(t)),
                ):
                    idle_handover.run_pass(rooms_list, now=1000.0)
                    r_wait = idle_handover.run_pass(rooms_list, now=1500.0)
                    self.assertEqual(r_wait["closed"], [])
                    r_done = idle_handover.run_pass(rooms_list, now=1905.0)
                    self.assertEqual(r_done["closed"], ["room-2"])
                    self.assertEqual(r_done["fallback_written"], ["t-silent"])
                hpath = idle_handover.handover_path("t-silent")
                self.assertTrue(hpath.is_file())
                self.assertIn("t-silent", hpath.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
