import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from roomdeck import conductor_notices, conductor_step, room, topics

ROOT = pathlib.Path(__file__).resolve().parents[1]


class ConductorStepTests(unittest.TestCase):
    def test_disabled_by_default_and_respects_kill_switch(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "state"
            cfg = pathlib.Path(tmp) / "config.json"
            cfg.write_text(json.dumps({}), encoding="utf-8")
            with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state), "ROOMDECK_CONFIG": str(cfg)}):
                self.assertFalse(conductor_step.is_enabled())
                res = conductor_step.step()
                self.assertEqual(res["status"], "disabled")

                cfg.write_text(json.dumps({"conductor": {"auto_step": True}}), encoding="utf-8")
                self.assertTrue(conductor_step.is_enabled())

                # Kill switch file overrides config.
                state.mkdir(parents=True, exist_ok=True)
                (state / conductor_step.KILL_SWITCH_FILENAME).write_text("off\n", encoding="utf-8")
                self.assertFalse(conductor_step.is_enabled())

    def test_step_drains_pass_flushes_notices_settles_done_and_reaps_orphan(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "state"
            cfg = pathlib.Path(tmp) / "config.json"
            cfg.write_text(
                json.dumps({
                    "conductor": {
                        "auto_step": True,
                        "notice_window_seconds": 180,
                        "orphan_idle_seconds": 600,
                    }
                }),
                encoding="utf-8",
            )
            with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state), "ROOMDECK_CONFIG": str(cfg)}):
                tdir = topics.folder()
                tdir.mkdir(parents=True, exist_ok=True)

                # 1. Open PASS ticket in receipt state.
                msg_path = tdir / "t-pass1.msg"
                msg_path.write_text("WHY: test\n", encoding="utf-8")
                (tdir / "t-pass1.json").write_text(
                    json.dumps({"id": "t-pass1", "action": "pass", "state": "receipt", "msg": str(msg_path)}),
                    encoding="utf-8",
                )

                # 2. Queued non-urgent notice older than 180s.
                conductor_notices.enqueue_or_deliver(
                    "room-1", "ACK", "t-ack1", "claimed", deliver_fn=lambda _: False, now=1000.0
                )

                # 3. Completed done RPT with close=request for room-2.
                topics.route("t-done1", "out.md", "room-2")
                rdir = tdir / "reports"
                rdir.mkdir(parents=True, exist_ok=True)
                (rdir / "t-done1-RPT.json").write_text(
                    json.dumps({
                        "room": "room-2",
                        "kind": "RPT",
                        "key": "t-done1",
                        "summary": "done art=/tmp/out.md close=request",
                        "ts": "2026-12-25T05:00:00Z",
                    }),
                    encoding="utf-8",
                )

                delivered = []
                closed = []

                def fake_deliver(target, line, **_kw):
                    delivered.append((target, line))
                    return True

                def fake_sessions(_now=None):
                    return [
                        {"name": "conductor", "room": True, "state": "input", "session_ref": "$1:%0:1", "idle_s": 10},
                        {"name": "room-2", "room": True, "state": "input", "session_ref": "$2:%1:1", "idle_s": 30},
                        {"name": "room-3", "room": True, "state": "standby", "session_ref": "$3:%2:1", "idle_s": 900},
                    ]

                def fake_close(target, **_kw):
                    closed.append(target)

                with (
                    mock.patch.object(conductor_step, "deliver_to_room", side_effect=fake_deliver),
                    mock.patch.object(conductor_step, "room_input_is_free", return_value=True),
                    mock.patch.object(conductor_step, "_list_rooms_with_idle", side_effect=fake_sessions),
                    mock.patch.object(conductor_step, "_safe_close_work_room", side_effect=fake_close),
                    mock.patch.object(topics, "refresh_card"),
                ):
                    res = conductor_step.step(now=1300.0)

                self.assertEqual(res["status"], "ok")
                self.assertEqual(res["notices"]["status"], "sent")
                self.assertEqual(res["passes_delivered"], ["t-pass1"])
                self.assertEqual(res["done_settled"], ["t-done1"])
                self.assertEqual(res["orphans_closed"], ["room-3"])
                self.assertEqual(closed, ["room-2", "room-3"])

                # Ticket transitioned to ready and traffic released.
                t_after = json.loads((tdir / "t-pass1.json").read_text(encoding="utf-8"))
                self.assertEqual(t_after["state"], "ready")
                traffic = json.loads((tdir / "traffic").read_text(encoding="utf-8"))
                self.assertTrue(traffic["t-done1"].get("released"))

                # Running step again is idempotent (t-done1 not re-settled).
                closed.clear()
                with (
                    mock.patch.object(conductor_step, "deliver_to_room", side_effect=fake_deliver),
                    mock.patch.object(conductor_step, "room_input_is_free", return_value=True),
                    mock.patch.object(conductor_step, "_list_rooms_with_idle", return_value=[]),
                    mock.patch.object(conductor_step, "_safe_close_work_room", side_effect=fake_close),
                    mock.patch.object(topics, "refresh_card"),
                ):
                    res2 = conductor_step.step(now=1310.0)
                self.assertEqual(res2["done_settled"], [])
                self.assertEqual(closed, [])

    def test_cli_wrapper_runs_from_any_cwd(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "state"
            cfg = pathlib.Path(tmp) / "config.json"
            cfg.write_text(json.dumps({}), encoding="utf-8")
            env = {**os.environ, "ROOMDECK_STATE": str(state), "ROOMDECK_CONFIG": str(cfg)}
            proc = subprocess.run(
                [sys.executable, str(ROOT / "bin" / "roomdeck-conductor-step"), "--status", "--json"],
                cwd=tmp,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertFalse(payload["enabled"])


if __name__ == "__main__":
    unittest.main()
