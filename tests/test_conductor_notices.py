import json
import os
import pathlib
import tempfile
import unittest
from unittest import mock

from roomdeck import conductor_notices, topics


class ConductorNoticesTests(unittest.TestCase):
    def test_batches_non_urgent_notices_for_window_and_flushes_together(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "state"
            cfg = pathlib.Path(tmp) / "config.json"
            cfg.write_text(json.dumps({"conductor": {"notice_window_seconds": 180}}), encoding="utf-8")
            with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state), "ROOMDECK_CONFIG": str(cfg)}):
                self.assertEqual(conductor_notices.window_seconds(), 180)
                delivered = []

                def deliver(line):
                    delivered.append(line)
                    return True

                # Two non-urgent notices within 3 minutes are held.
                res1 = conductor_notices.enqueue_or_deliver(
                    "room-1", "ACK", "t-1", "claimed t-1", deliver_fn=deliver, now=1000.0
                )
                self.assertEqual(res1["status"], "held")
                res2 = conductor_notices.enqueue_or_deliver(
                    "room-2", "RPT", "t-2", "done art=/tmp/r.md close=request", deliver_fn=deliver, now=1060.0
                )
                self.assertEqual(res2["status"], "held")
                self.assertEqual(delivered, [])

                # Before 180s elapsed from first notice (1000 + 180 = 1180), flush_due still holds.
                f_early = conductor_notices.flush_due(deliver, now=1179.0)
                self.assertEqual(f_early["status"], "held")
                self.assertEqual(delivered, [])

                # At 180s elapsed, both notices flush in one bundled message.
                f_due = conductor_notices.flush_due(deliver, now=1180.0)
                self.assertEqual(f_due["status"], "sent")
                self.assertEqual(f_due["count"], 2)
                self.assertEqual(len(delivered), 1)
                self.assertIn("t-1", delivered[0])
                self.assertIn("t-2", delivered[0])
                self.assertEqual(conductor_notices.pending_notices(), [])

    def test_urgent_notice_bypasses_window_and_flushes_held_items(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "state"
            cfg = pathlib.Path(tmp) / "config.json"
            cfg.write_text(json.dumps({"conductor": {"notice_window_seconds": 180}}), encoding="utf-8")
            with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state), "ROOMDECK_CONFIG": str(cfg)}):
                delivered = []
                deliver = lambda line: (delivered.append(line) or True)

                conductor_notices.enqueue_or_deliver("room-1", "ACK", "t-1", "claimed", deliver_fn=deliver, now=2000.0)
                self.assertEqual(delivered, [])

                # Urgent ASK ruling flushes immediately along with the held ACK (both with and without colon).
                res = conductor_notices.enqueue_or_deliver(
                    "room-2", "RPT", "t-2", "park art=/tmp/report.md ruling=ASK", deliver_fn=deliver, now=2010.0
                )
                self.assertEqual(res["status"], "sent")
                self.assertEqual(res["count"], 2)
                self.assertEqual(len(delivered), 1)
                self.assertIn("t-1", delivered[0])
                self.assertIn("ruling=ASK", delivered[0])

    def test_disabled_by_default_delivers_immediately(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "state"
            cfg = pathlib.Path(tmp) / "config.json"
            cfg.write_text(json.dumps({}), encoding="utf-8")
            with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state), "ROOMDECK_CONFIG": str(cfg)}):
                self.assertEqual(conductor_notices.window_seconds(), 0)
                delivered = []
                res = conductor_notices.enqueue_or_deliver(
                    "room-1", "ACK", "t-1", "claimed", deliver_fn=lambda line: (delivered.append(line) or True), now=3000.0
                )
                self.assertEqual(res["status"], "sent")
                self.assertEqual(len(delivered), 1)

    def test_failed_delivery_keeps_notices_queued(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "state"
            cfg = pathlib.Path(tmp) / "config.json"
            cfg.write_text(json.dumps({"conductor": {"notice_window_seconds": 180}}), encoding="utf-8")
            with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state), "ROOMDECK_CONFIG": str(cfg)}):
                conductor_notices.enqueue_or_deliver("room-1", "ACK", "t-1", "claimed", deliver_fn=lambda _: False, now=1000.0)
                f_fail = conductor_notices.flush_due(lambda _: False, now=1200.0)
                self.assertEqual(f_fail["status"], "not_submitted")
                self.assertEqual(len(conductor_notices.pending_notices()), 1)


if __name__ == "__main__":
    unittest.main()
