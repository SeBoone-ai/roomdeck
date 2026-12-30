"""Tests for PR 4: four-layer routing, shared PASS formatter, and project-first questions."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from roomdeck import ask_store, board, conductor_step, project_rooms, room, topics  # noqa: E402
from roomdeck.board import store as board_store  # noqa: E402


class ProjectRoutingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.home = self.base / "home"
        self.state = self.base / "state"
        self.cfg_dir = self.base / "cfg"
        self.home.mkdir(parents=True)
        self.state.mkdir(parents=True)
        self.cfg_dir.mkdir(parents=True)
        self.cfg_path = self.cfg_dir / "config.json"
        self.cfg_path.write_text(json.dumps({
            "taskboard": {"enabled": True},
            "project_rooms": {"enabled": True, "idle_minutes": 30, "max_awake": 3},
            "conductor": {"auto_step": False, "notice_window_seconds": 0},
        }), encoding="utf-8")
        self.env_patch = mock.patch.dict(os.environ, {
            "HOME": str(self.home),
            "ROOMDECK_STATE_DIR": str(self.state),
            "ROOMDECK_CONFIG": str(self.cfg_path),
            "ROOMDECK_BOARD_DB": str(self.state / "board.sqlite3"),
        }, clear=False)
        self.env_patch.start()
        self.project_id = board_store.create_project(name="Demo Alpha", work_dir=str(self.home))["id"]
        self.pj_room = room.project_room_name(self.project_id)

    def tearDown(self):
        self.env_patch.stop()
        self.tmp.cleanup()

    def test_pass_format_with_and_without_project_and_retry(self):
        sent = []
        p_res = topics.direct_pass(
            why="Add widget", ctx="Demo", out="Widget PR", done="Tests pass",
            project=self.project_id, ref="main-ref", source="src",
            deliver=lambda target, line: sent.append((target, line)) or False,
        )
        n_res = topics.direct_pass(
            why="Quick fix", ctx="Local", out="Fix", done="Done",
            ref="main-ref", source="src",
            deliver=lambda target, line: sent.append((target, line)) or False,
        )
        self.assertIn(f"project={self.project_id}", sent[0][1])
        self.assertNotIn("project=", sent[1][1])

        retried = []
        with mock.patch.object(conductor_step, "room_input_is_free", return_value=True), \
                mock.patch.object(conductor_step, "deliver_to_room", side_effect=lambda t, l: retried.append((t, l)) or True):
            delivered = conductor_step._drain_pending_passes(1000.0)

        self.assertIn(p_res["id"], delivered)
        self.assertIn(n_res["id"], delivered)
        p_retry = [l for _, l in retried if p_res["id"] in l][0]
        n_retry = [l for _, l in retried if n_res["id"] in l][0]
        self.assertIn(f"project={self.project_id}", p_retry)
        self.assertNotIn("project=", n_retry)

    def test_full_four_layer_flow_and_ticket_closing(self):
        p_res = topics.direct_pass(
            why="Ship feature", ctx="Repo", out="Feature X", done="Verified",
            project=self.project_id, ref="main-ref", source="src",
            deliver=lambda t, l: True,
        )
        tid = p_res["id"]
        with mock.patch.object(project_rooms, "wake", return_value={"status": "ok"}) as mock_wake:
            assigned = project_rooms.assign(tid)
        self.assertEqual(assigned["status"], "assigned")
        self.assertEqual(assigned["project"], self.project_id)
        mock_wake.assert_called_once()

        # Idempotent assign
        with mock.patch.object(project_rooms, "wake", return_value={"status": "ok"}) as mock_wake2:
            assigned2 = project_rooms.assign(tid)
        self.assertEqual(assigned2["status"], "assigned")
        mock_wake2.assert_called_once()

        # Active card shows project name, not conductor
        active, _, _ = topics.card()
        self.assertIn("Demo Alpha", active)
        self.assertNotIn(f"conductor Feature X ({tid})", active)

        # request-worker stores brief and notifies conductor
        brief_src = self.base / "brief.md"
        brief_src.write_text("# Task brief\n", encoding="utf-8")
        c_msgs = []
        req = project_rooms.request_worker(
            self.project_id, "job-1", str(brief_src),
            deliver_fn=lambda t, l: c_msgs.append((t, l)) or True,
        )
        self.assertTrue(Path(req["brief"]).is_file())
        self.assertTrue(any("WORKER-REQ" in l for _, l in c_msgs))

        # route preserves project, ticket, board_task on re-route
        topics.route("job-1", "Feature X", "room-1", project=self.project_id, ticket=tid, board_task=assigned["board_task"])
        topics.release("room-1", "job-1")
        # Project ticket stays open even after worker job is released!
        active_after_release, _, _ = topics.card()
        self.assertIn(tid, active_after_release)

        # Re-route carries metadata forward
        topics.route("job-1", "Feature X", "room-2")
        jobs = topics.read_json(topics.folder() / "traffic", {})
        self.assertEqual(jobs["job-1"]["project"], self.project_id)
        self.assertEqual(jobs["job-1"]["ticket"], tid)
        self.assertEqual(jobs["job-1"]["board_task"], assigned["board_task"])

        # Project finishes ticket -> disappears from Active
        project_rooms.finish(tid)
        active_done, _, _ = topics.card()
        self.assertNotIn(tid, active_done)

    def test_non_project_ticket_closes_when_linked_job_released(self):
        res = topics.direct_pass(
            why="Solo", ctx="Local", out="Solo work", done="Done",
            ref="main-ref", source="src", deliver=lambda t, l: True,
        )
        tid = res["id"]
        topics.accept(tid)
        topics.route("solo-1", "Solo work", "room-1", ticket=tid)
        topics.release("room-1", "solo-1")
        active, _, _ = topics.card()
        self.assertNotIn(tid, active)
        self.assertEqual(topics.record(tid)["state"], "done")

    def test_report_delivery_respects_auto_step_and_ack_does_not_wake(self):
        topics.route("job-r1", "Out", "room-1", project=self.project_id)
        c_sent = []
        with mock.patch.object(project_rooms, "wake") as mock_wake, \
                mock.patch.object(topics, "_deliver_line", side_effect=lambda t, l: c_sent.append((t, l)) or True):
            topics.record_report("room-1", "ACK", "job-r1", "accepted")
            mock_wake.assert_not_called()
            self.assertEqual(len(c_sent), 1)  # auto_step is OFF

            topics.record_report("room-1", "RPT", "job-r1", "done art=x")
            mock_wake.assert_called_once()
            self.assertEqual(len(c_sent), 2)  # auto_step is OFF

        # Turn auto_step ON -> report goes to project room only
        self.cfg_path.write_text(json.dumps({
            "taskboard": {"enabled": True},
            "project_rooms": {"enabled": True},
            "conductor": {"auto_step": True, "notice_window_seconds": 0},
        }), encoding="utf-8")
        c_sent.clear()
        with mock.patch.object(project_rooms, "wake") as mock_wake, \
                mock.patch.object(topics, "_deliver_line", side_effect=lambda t, l: c_sent.append((t, l)) or True):
            topics.record_report("room-1", "RPT", "job-r1", "park art=y")
            mock_wake.assert_called_once()
            self.assertEqual(c_sent, [])

    def test_answer_never_reaches_reused_room_and_routes_to_right_handover(self):
        h1 = self.base / "h1.md"
        h2 = self.base / "h2.md"
        h1.write_text("# Job A\n", encoding="utf-8")
        h2.write_text("# Job B\n", encoding="utf-8")

        topics.route("job-a", "A", "room-1", project=self.project_id)
        topics.hold_job("job-a", str(h1))
        topics.route("job-b", "B", "room-1", project=self.project_id)
        topics.hold_job("job-b", str(h2))

        q1 = project_rooms.submit_question(
            self.project_id, job_key="job-a", source_room="room-1",
            session_ref="old-ref-a", text="Which flag?", wake_room=False,
        )
        sent = []
        fake_ok = mock.Mock(returncode=0)
        with mock.patch.object(room, "tmux", return_value=fake_ok), \
                mock.patch.object(room, "session_ref", return_value="new-reused-ref"):
            ans = project_rooms.answer_question(q1["id"], "Use --fast", deliver_fn=lambda t, l: sent.append((t, l)) or True)

        self.assertEqual(ans["status"], "handover")
        self.assertEqual(ans["handover"], str(h1))
        self.assertIn("Use --fast", h1.read_text(encoding="utf-8"))
        self.assertNotIn("Use --fast", h2.read_text(encoding="utf-8"))
        self.assertFalse(any(t == "room-1" for t, _ in sent))

    def test_ask_cli_project_first_and_user_required_bypass(self):
        import importlib.machinery
        import importlib.util
        loader = importlib.machinery.SourceFileLoader("roomdeck_ask_cli", str(ROOT / "bin" / "roomdeck-ask"))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)

        topics.route("job-q", "Q", "room-1", project=self.project_id)
        with mock.patch.object(project_rooms, "wake", return_value={"status": "ok"}):
            rc = mod.main(["add", "--from", "room-1", "--json", "Can I change color?"])
        self.assertEqual(rc, 0)
        self.assertEqual(len(project_rooms.open_questions(self.project_id)), 1)
        self.assertEqual(len(ask_store.read_raw_asks()), 0)

        rc2 = mod.main(["add", "--from", "room-1", "--user-required", "--json", "Approve billing?"])
        self.assertEqual(rc2, 0)
        self.assertEqual(len(ask_store.read_raw_asks()), 1)

    def test_timeouts_escalate_question_and_inbox(self):
        old_ts = 1000.0
        now_ts = old_ts + (16 * 60)
        project_rooms.submit_question(
            self.project_id, job_key="job-t", source_room="room-1",
            session_ref="ref-1", text="Need decision", ts=old_ts, wake_room=False,
        )
        c_sent = []
        with mock.patch.object(topics, "_deliver_line", side_effect=lambda t, l: c_sent.append((t, l)) or True):
            res = project_rooms._escalate_timeouts(now=now_ts)

        self.assertEqual(len(res["questions"]), 1)
        self.assertEqual(len(res["inbox"]), 1)
        self.assertEqual(len(ask_store.read_raw_asks()), 1)
        self.assertTrue(any("PROJECT-UNREACHABLE" in l for _, l in c_sent))


if __name__ == "__main__":
    unittest.main()
