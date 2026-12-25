import json
import os
import pathlib
import tempfile
import unittest
from unittest import mock

from roomdeck import conductor_step, idle_handover, topics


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

    def test_requests_handover_and_closes_when_handover_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "state"
            cfg = pathlib.Path(tmp) / "config.json"
            cfg.write_text(
                json.dumps({"conductor": {"idle_handover_close": {"enabled": True, "idle_minutes": 30, "answer_minutes": 15}}}),
                encoding="utf-8",
            )
            with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state), "ROOMDECK_CONFIG": str(cfg)}):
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
                    {"name": "room-1", "room": True, "state": "standby", "open_turn": False, "pending_action": None, "session_ref": "$1:%1:1", "idle_s": 2000.0},
                ]
                sent = []
                closed = []

                with (
                    mock.patch.object(conductor_step, "deliver_to_room", side_effect=lambda t, txt: (sent.append((t, txt)) or True)),
                    mock.patch.object(conductor_step, "_safe_close_work_room", side_effect=lambda t, **_kw: closed.append(t)),
                ):
                    # Pass 1: quiet >= 30m -> requests HANDOVER, does not close yet.
                    r1 = idle_handover.run_pass(rooms_list, now=5000.0)
                    self.assertEqual(r1["status"], "ok")
                    self.assertEqual(r1["requested"], ["t-park1"])
                    self.assertEqual(r1["closed"], [])
                    self.assertEqual(len(sent), 1)
                    self.assertIn("HANDOVER t-park1", sent[0][1])

                    # Worker writes the handover file.
                    hpath = idle_handover.handover_path("t-park1")
                    hpath.parent.mkdir(parents=True, exist_ok=True)
                    hpath.write_text("# Handover\nWaiting on review.\n", encoding="utf-8")

                    # Pass 2: handover file exists -> holds job and closes room-1.
                    r2 = idle_handover.run_pass(rooms_list, now=5060.0)
                    self.assertEqual(r2["closed"], ["room-1"])
                    self.assertEqual(closed, ["room-1"])

                traffic = json.loads((topics.folder() / "traffic").read_text(encoding="utf-8"))
                self.assertEqual(traffic["t-park1"]["state"], "hold")
                self.assertEqual(traffic["t-park1"]["handover_path"], str(hpath))
                self.assertTrue(traffic["t-park1"]["released"])
                self.assertIn(str(hpath), idle_handover.resume_brief("t-park1"))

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
                    {"name": "room-2", "room": True, "state": "standby", "open_turn": False, "pending_action": None, "session_ref": "$2:%2:1", "idle_s": 2100.0},
                ]
                closed = []
                with (
                    mock.patch.object(conductor_step, "deliver_to_room", return_value=True),
                    mock.patch.object(conductor_step, "_safe_close_work_room", side_effect=lambda t, **_kw: closed.append(t)),
                ):
                    idle_handover.run_pass(rooms_list, now=1000.0)
                    # Before 15 min timeout, still waiting.
                    r_wait = idle_handover.run_pass(rooms_list, now=1500.0)
                    self.assertEqual(r_wait["closed"], [])
                    # After 15 min timeout (1000 + 900 = 1900), auto-fallback handover written & closed.
                    r_done = idle_handover.run_pass(rooms_list, now=1905.0)
                    self.assertEqual(r_done["closed"], ["room-2"])
                    self.assertEqual(r_done["fallback_written"], ["t-silent"])
                hpath = idle_handover.handover_path("t-silent")
                self.assertTrue(hpath.is_file())
                self.assertIn("t-silent", hpath.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
