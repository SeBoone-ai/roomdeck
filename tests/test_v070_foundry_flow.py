import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from roomdeck import foundry, foundry_flow, topics


class TestV070FoundryFlow(unittest.TestCase):
    def test_classify_node_all_rules(self):
        cases = [
            (("done", False, False, False, "build"), ("done", "done", "")),
            (("needs_you", True, False, False, "build"), ("needs_you", "review", "Needs you")),
            (("working", True, True, True, "build"), ("doing", "review", "Review")),
            (("working", True, False, False, "plan"), ("doing", "plan", "")),
            (("working", True, False, True, "build"), ("doing", "build", "Review")),
            (("waiting", False, False, False, ""), ("waiting", "waiting", "")),
            (("paused", False, False, False, ""), ("waiting", "waiting", "Paused")),
            (("unknown", True, False, False, ""), ("doing", "build", "Unknown")),
            (("unknown", False, False, False, ""), ("open", "waiting", "Unknown")),
            (("idle", True, False, False, "build"), ("doing", "build", "Ready")),
            (("resting", False, False, False, ""), ("open", "waiting", "Resting")),
            (("idle", False, False, False, "plan"), ("open", "plan", "Queued")),
            (("idle", False, False, False, ""), ("open", "waiting", "Queued")),
        ]
        for (st, live, only_rev, has_rev, lane), expected in cases:
            got = foundry_flow.classify_node(
                st,
                has_live_room=live,
                only_review_rooms=only_rev,
                has_review_room=has_rev,
                job_lane=lane,
            )
            self.assertEqual(got, expected, (st, live, only_rev, has_rev, lane))

    def test_build_payload_flow_allowlist_and_action_hash_no_leak(self):
        board = {
            "status": "ok",
            "projects": [{"id": "proj_1", "name": "Alpha", "archived": False}],
            "tasks": [
                {
                    "id": "task_1",
                    "project_id": "proj_1",
                    "title": "Build UI",
                    "status": "open",
                    "waiting_on": "",
                    "remaining": [],
                    "room_name": "",
                    "due_date": "2026-12-01",
                    "created_at": "2026-12-01T00:00:00Z",
                    "updated_at": "2026-12-31T10:00:00Z",
                },
                {
                    "id": "task_2",
                    "project_id": "proj_1",
                    "title": "Review PR",
                    "status": "open",
                    "waiting_on": "",
                    "remaining": [],
                    "room_name": "",
                    "due_date": "",
                    "created_at": "2026-12-01T00:00:00Z",
                    "updated_at": "2026-12-31T10:00:00Z",
                },
            ],
            "done": [{"id": "task_done", "project_id": "proj_1", "title": "Old", "done_at": "2026-12-30T00:00:00Z", "estimated": True}],
            "done_counts": {"proj_1": 7},
        }
        rows = [
            {"name": "main", "room": True, "id": "$1", "state": "input", "created": 100},
            {
                "name": "room-1",
                "room": True,
                "id": "$2",
                "state": "working",
                "created": 100,
                "label": "build",
            },
            {
                "name": "room-2",
                "room": True,
                "id": "$3",
                "state": "approval",
                "created": 100,
                "pendingAction": {"id": "SUPER_SECRET_CMD_123", "kind": "permission_approval", "command": "rm -rf /secret"},
            },
        ]
        jobs = {
            "job_build": {"board_task": "task_1", "project": "proj_1", "room": "room-1", "lane": "build", "at": 200},
            "rev-job": {"board_task": "task_2", "project": "proj_1", "room": "room-2", "at": 200, "after": ["job_build"]},
        }
        payload = foundry.build_payload(rows, [], board, jobs, now=1767175200.0)
        raw_json = json.dumps(payload)
        self.assertNotIn("SUPER_SECRET_CMD_123", raw_json)
        self.assertNotIn("rm -rf /secret", raw_json)

        rem = [r for r in payload["reminds"] if r["kind"] == "approval"][0]
        self.assertEqual(len(rem["action"]), 12)
        self.assertRegex(rem["action"], r"^[0-9a-f]{12}$")

        flow = payload["flow"]
        self.assertFalse(flow["more"])
        self.assertEqual(flow["cols"]["proj_1"]["done"], 7)
        self.assertEqual(flow["cols"]["proj_1"]["doing"], 1)
        self.assertEqual(flow["cols"]["proj_1"]["needs_you"], 1)
        nodes = {n["id"]: n for n in flow["nodes"]}
        self.assertEqual(nodes["task_1"]["lane"], "build")
        self.assertEqual(nodes["task_2"]["lane"], "review")
        self.assertEqual(nodes["task_2"]["after"], ["task_1"])
        self.assertNotIn("room:main", nodes)

    def test_topics_route_stores_and_carries_lane(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp)
            with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state_dir)}):
                topics.route("JOB-L", "plan.md", "room-1", lane="plan")
                topics.hold_job("JOB-L", state_dir / "h.md")
                topics.route("JOB-L", "plan.md", "room-2")
                traffic = json.loads((state_dir / "topics" / "traffic").read_text(encoding="utf-8"))
                self.assertEqual(traffic["JOB-L"]["lane"], "plan")
                with self.assertRaises(ValueError):
                    topics.route("JOB-BAD", "x", "room-3", lane="invalid")

    def test_flow_cap_preserves_counts(self):
        tasks = [
            {
                "id": f"task_{i}",
                "project_id": "proj_1",
                "title": f"Task {i}",
                "status": "open",
                "remaining": [],
                "room_name": "",
                "due_date": "",
                "created_at": "2026-12-01T00:00:00Z",
                "updated_at": "2026-12-31T10:00:00Z",
            }
            for i in range(215)
        ]
        board = {
            "status": "ok",
            "projects": [{"id": "proj_1", "name": "Big", "archived": False}],
            "tasks": tasks,
            "done": [],
            "done_counts": {"proj_1": 12},
        }
        flow = foundry_flow.build_flow([], [], board, {}, {})
        self.assertTrue(flow["more"])
        self.assertEqual(len(flow["nodes"]), 200)
        self.assertEqual(flow["cols"]["proj_1"]["open"], 215)
        self.assertEqual(flow["cols"]["proj_1"]["done"], 12)


if __name__ == "__main__":
    unittest.main()
