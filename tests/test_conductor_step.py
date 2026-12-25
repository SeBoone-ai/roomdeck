import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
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

                state.mkdir(parents=True, exist_ok=True)
                (state / conductor_step.KILL_SWITCH_FILENAME).write_text("off\n", encoding="utf-8")
                self.assertFalse(conductor_step.is_enabled())

    def test_step_drains_real_direct_pass_respects_cooldown_and_guards_orphans_and_recycled_rooms(self):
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

                # 1. Real direct_pass ticket where initial delivery failed (called unset, no `msg` key stored in JSON).
                dp = topics.direct_pass(
                    why="need test",
                    ctx="local repo",
                    out="report.md",
                    done="pytest green",
                    ref="main-ref",
                    source="main-src",
                    deliver=lambda _t, _l: False,
                )
                pass_id = dp["id"]
                expected_msg_path = str(tdir / f"{pass_id}.msg")

                # 2. Queued non-urgent notice older than 180s.
                conductor_notices.enqueue_or_deliver(
                    "room-1", "ACK", "t-ack1", "claimed", deliver_fn=lambda _: False, now=1000.0
                )

                # 3. Completed done RPT with close=request for room-2 (valid active job, report newer than room & route).
                topics.route("t-done1", "out.md", "room-2")
                # Also previously routed & released room-3 (conductor-owned orphan eligible for reap).
                topics.route("t-old3", "old.md", "room-3")
                topics.release("room-3", "t-old3")
                # Stale done report for room-5 that was already released and recycled later.
                topics.route("t-stale5", "stale.md", "room-5")
                topics.release("room-5", "t-stale5")

                rdir = tdir / "reports"
                rdir.mkdir(parents=True, exist_ok=True)
                now_after_route = conductor_step._now_iso(time.time() + 10)
                (rdir / "t-done1-RPT.json").write_text(
                    json.dumps({
                        "room": "room-2",
                        "kind": "RPT",
                        "key": "t-done1",
                        "summary": "done art=/tmp/out.md close=request",
                        "ts": now_after_route,
                    }),
                    encoding="utf-8",
                )
                (rdir / "t-stale5-RPT.json").write_text(
                    json.dumps({
                        "room": "room-5",
                        "kind": "RPT",
                        "key": "t-stale5",
                        "summary": "done art=/tmp/stale.md close=request",
                        "ts": "2026-12-25T04:00:00Z",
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
                        {"name": "conductor", "room": True, "state": "input", "id": "id-c", "created": "1000", "idle_s": 10},
                        {"name": "room-2", "room": True, "state": "input", "id": "id-2", "parent": "conductor", "created": "1700000000", "idle_s": 30},
                        {"name": "room-3", "room": True, "state": "standby", "id": "id-3", "parent": "conductor", "created": "1000", "idle_s": 900},
                        # User-opened room-4: parent != conductor -> MUST NOT be reaped!
                        {"name": "room-4", "room": True, "state": "standby", "id": "id-4", "parent": "", "created": "1000", "idle_s": 900},
                        # Recycled room-5 with new job or fresh creation -> MUST NOT be closed by stale report!
                        {"name": "room-5", "room": True, "state": "input", "id": "id-5", "parent": "conductor", "created": "1900000000", "idle_s": 20},
                    ]

                def fake_close(target, *, identity=None):
                    closed.append((target, identity))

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
                self.assertEqual(res["passes_delivered"], [pass_id])
                self.assertEqual(res["done_settled"], ["t-done1"])
                self.assertEqual(res["orphans_closed"], ["room-3"])
                self.assertEqual(closed, [("room-2", "id-2"), ("room-3", "id-3")])

                # Verify delivered PASS included the real .msg file path!
                pass_lines = [line for target, line in delivered if target == "conductor" and pass_id in line]
                self.assertEqual(len(pass_lines), 1)
                self.assertIn(f"read {expected_msg_path}", pass_lines[0])

                # Ticket stays in receipt with `called` stamped, so an immediate second pass does NOT repeat PASS.
                t_after = json.loads((tdir / f"{pass_id}.json").read_text(encoding="utf-8"))
                self.assertEqual(t_after["state"], "receipt")
                self.assertEqual(t_after["called"], 1300.0)

                delivered.clear()
                closed.clear()
                with (
                    mock.patch.object(conductor_step, "deliver_to_room", side_effect=fake_deliver),
                    mock.patch.object(conductor_step, "room_input_is_free", return_value=True),
                    mock.patch.object(conductor_step, "_list_rooms_with_idle", return_value=[]),
                    mock.patch.object(conductor_step, "_safe_close_work_room", side_effect=fake_close),
                    mock.patch.object(topics, "refresh_card"),
                ):
                    res2 = conductor_step.step(now=1310.0)
                self.assertEqual(res2["passes_delivered"], [])
                self.assertEqual(res2["done_settled"], [])

    def test_real_throwaway_tmux_socket_close_via_safe_close_work_room(self):
        with tempfile.TemporaryDirectory() as tmp:
            td = pathlib.Path(tmp)
            state = td / "state"
            sock = state / "test-close.sock"
            work = td / "work"
            work.mkdir()
            state.mkdir(parents=True, mode=0o700)
            env = {"ROOMDECK_STATE": str(state), "ROOMDECK_TMUX_SOCKET": str(sock)}
            with mock.patch.dict(os.environ, env):
                try:
                    # Open a real room-1 on the throwaway tmux socket.
                    opened = room.open_room("shell", work, name="close-check")
                    self.assertEqual(opened, "room-1")
                    live = [r for r in room.sessions() if r["name"] == "room-1"]
                    self.assertEqual(len(live), 1)
                    row_id = live[0]["id"]

                    # Call the REAL _safe_close_work_room (no mocking room.close_room!).
                    conductor_step._safe_close_work_room("room-1", identity=row_id)

                    remaining = [r for r in room.sessions() if r["name"] == "room-1"]
                    self.assertEqual(remaining, [])
                finally:
                    subprocess.run(["tmux", "-S", str(sock), "kill-server"], capture_output=True)

    def test_maintenance_tick_flushes_notices_even_when_auto_step_off(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "state"
            cfg = pathlib.Path(tmp) / "config.json"
            cfg.write_text(json.dumps({"conductor": {"auto_step": False, "notice_window_seconds": 180}}), encoding="utf-8")
            with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state), "ROOMDECK_CONFIG": str(cfg)}):
                conductor_notices.enqueue_or_deliver(
                    "room-1", "ACK", "t-n1", "claimed", deliver_fn=lambda _: False, now=1000.0
                )
                delivered = []
                with (
                    mock.patch.object(conductor_step, "room_input_is_free", return_value=True),
                    mock.patch.object(conductor_step, "deliver_to_room", side_effect=lambda t, l: (delivered.append((t, l)) or True)),
                ):
                    res = conductor_step.maintenance_tick(now=1200.0)
                self.assertEqual(res["mode"], "partial")
                self.assertEqual(res["notices"]["status"], "sent")
                self.assertEqual(len(delivered), 1)

    def test_orphan_reaper_never_closes_hand_opened_room_reusing_routed_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "state"
            cfg = pathlib.Path(tmp) / "config.json"
            cfg.write_text(
                json.dumps({"conductor": {"auto_step": True, "orphan_idle_seconds": 600}}),
                encoding="utf-8",
            )
            with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state), "ROOMDECK_CONFIG": str(cfg)}):
                # Previously route & release a job on room-1 so room-1 exists in topics/traffic history.
                topics.route("t-old1", "old.md", "room-1")
                topics.release("room-1", "t-old1")

                closed = []

                def fake_sessions(_now=None):
                    return [
                        # Hand-opened room reusing room-1 with a new id and empty parent: MUST stay open.
                        {
                            "name": "room-1",
                            "room": True,
                            "state": "standby",
                            "id": "id-manual-new",
                            "parent": "",
                            "created": "1700000000",
                            "idle_s": 900,
                        },
                        # Conductor-owned orphan: MUST be reaped.
                        {
                            "name": "room-2",
                            "room": True,
                            "state": "standby",
                            "id": "id-cond-orphan",
                            "parent": "conductor",
                            "created": "1700000000",
                            "idle_s": 900,
                        },
                    ]

                with (
                    mock.patch.object(conductor_step, "room_input_is_free", return_value=False),
                    mock.patch.object(conductor_step, "_list_rooms_with_idle", side_effect=fake_sessions),
                    mock.patch.object(
                        conductor_step,
                        "_safe_close_work_room",
                        side_effect=lambda t, *, identity=None: closed.append((t, identity)),
                    ),
                    mock.patch.object(topics, "refresh_card"),
                ):
                    res = conductor_step.step(now=1700001000.0)

                self.assertEqual(res["orphans_closed"], ["room-2"])
                self.assertEqual(closed, [("room-2", "id-cond-orphan")])

    def test_done_settle_guards_string_created_and_rerouted_job_timestamp(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "state"
            cfg = pathlib.Path(tmp) / "config.json"
            cfg.write_text(
                json.dumps({"conductor": {"auto_step": True, "orphan_idle_seconds": 3600}}),
                encoding="utf-8",
            )
            with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state), "ROOMDECK_CONFIG": str(cfg)}):
                tdir = topics.folder()
                rdir = tdir / "reports"
                rdir.mkdir(parents=True, exist_ok=True)

                # Case 1 (isolates string `created`): job routed at 03:00Z, stale report at 04:00Z (1798171200),
                # but live room-1 was created LATER at 1798175000 (as string, matching room.sessions()).
                topics.route("t-rework1", "out1.md", "room-1")
                # Case 2 (isolates `job["at"]`): room-2 existed earlier (created 1798170000), old report at 04:00Z,
                # job re-routed at 05:00Z -> must NOT settle even though created < report ts.
                topics.route("t-rework2", "out2.md", "room-2")
                # Case 3 (positive control): job routed at 03:30Z, string created 1798170000, report at 04:00Z -> settles.
                topics.route("t-fresh3", "out3.md", "room-3")

                traffic_path = tdir / "traffic"
                jobs = json.loads(traffic_path.read_text(encoding="utf-8"))
                jobs["t-rework1"]["at"] = "2026-12-25T03:00:00Z"
                jobs["t-rework2"]["at"] = "2026-12-25T05:00:00Z"
                jobs["t-fresh3"]["at"] = "2026-12-25T03:30:00Z"
                traffic_path.write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")

                for key, rname in (("t-rework1", "room-1"), ("t-rework2", "room-2"), ("t-fresh3", "room-3")):
                    (rdir / f"{key}-RPT.json").write_text(
                        json.dumps({
                            "room": rname,
                            "kind": "RPT",
                            "key": key,
                            "summary": f"done art=/tmp/{key}.md close=request",
                            "ts": "2026-12-25T04:00:00Z",
                        }),
                        encoding="utf-8",
                    )

                closed = []

                def fake_sessions(_now=None):
                    return [
                        {"name": "room-1", "room": True, "state": "input", "id": "id-1", "parent": "conductor", "created": "1798175000", "idle_s": 10},
                        {"name": "room-2", "room": True, "state": "input", "id": "id-2", "parent": "conductor", "created": "1798170000", "idle_s": 10},
                        {"name": "room-3", "room": True, "state": "input", "id": "id-3", "parent": "conductor", "created": "1798170000", "idle_s": 10},
                    ]

                with (
                    mock.patch.object(conductor_step, "room_input_is_free", return_value=False),
                    mock.patch.object(conductor_step, "_list_rooms_with_idle", side_effect=fake_sessions),
                    mock.patch.object(
                        conductor_step,
                        "_safe_close_work_room",
                        side_effect=lambda t, *, identity=None: closed.append((t, identity)),
                    ),
                    mock.patch.object(topics, "refresh_card"),
                ):
                    res = conductor_step.step(now=1798176000.0)

                self.assertEqual(res["done_settled"], ["t-fresh3"])
                self.assertEqual(closed, [("room-3", "id-3")])
                after_jobs = json.loads(traffic_path.read_text(encoding="utf-8"))
                self.assertFalse(after_jobs["t-rework1"].get("released"))
                self.assertFalse(after_jobs["t-rework2"].get("released"))
                self.assertTrue(after_jobs["t-fresh3"].get("released"))

    def test_list_rooms_with_idle_does_not_treat_string_created_as_logless_idle_time(self):
        fake_rows = [
            {"name": "room-1", "room": True, "id": "id-1", "parent": "conductor", "created": "1000"},
        ]
        with (
            mock.patch.object(room, "sessions", return_value=fake_rows),
            mock.patch.object(
                conductor_step.chat,
                "room_status",
                return_value={"open_turn": False, "pending_action": None, "log_mtime": None},
            ),
        ):
            rows = conductor_step._list_rooms_with_idle(now=5000.0)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["idle_s"], 0.0)
        self.assertEqual(rows[0]["created"], "1000")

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
