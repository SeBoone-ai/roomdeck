"""Tests for public TaskBoard Metrics, Artifacts, and Foundry dynamic chain sort."""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import unittest
from pathlib import Path

from roomdeck.board import artifacts, metrics

ROOT = Path(__file__).resolve().parent.parent


class TestBoardMetrics(unittest.TestCase):
    def test_compute_metrics_counts_and_unavailable(self) -> None:
        today = dt.date(2026, 12, 31)
        projects = [
            {"id": "p1", "name": "Alpha"},
            {"id": "p2", "name": "Beta"},
        ]
        tasks = [
            {"id": "t1", "project_id": "p1", "status": "open", "computed_state": "needs_you", "due_date": "2026-12-29"},
            {"id": "t2", "project_id": "p1", "status": "open", "computed_state": "working", "due_date": "2027-01-05"},
            {"id": "t3", "project_id": "p2", "status": "done", "computed_state": "done", "done_at": "2026-12-30T10:00:00Z", "done_estimated": False},
            {"id": "t4", "project_id": "p2", "status": "done", "computed_state": "done", "done_at": "2026-12-20T10:00:00Z", "done_estimated": True},
        ]
        res = metrics.compute_metrics(projects, tasks, today=today)
        self.assertEqual(res["kpis"]["open"], 2)
        self.assertEqual(res["kpis"]["needs_you"], 1)
        self.assertEqual(res["kpis"]["working"], 1)
        self.assertEqual(res["kpis"]["overdue"], 1)
        self.assertEqual(res["kpis"]["done_7d"], 1)
        self.assertEqual(res["kpis"]["done_14d"], 2)
        self.assertEqual(len(res["throughput"]), 14)
        tp_map = {row["day"]: row for row in res["throughput"]}
        self.assertEqual(tp_map["2026-12-30"]["done"], 1)
        self.assertEqual(tp_map["2026-12-20"]["estimated"], 1)
        unavail_ids = {u["id"] for u in res["unavailable"]}
        self.assertEqual(unavail_ids, {"tokens", "quota", "reviews"})


class TestBoardArtifacts(unittest.TestCase):
    def test_collect_artifacts_filters_safe_urls_and_days(self) -> None:
        now = dt.datetime(2026, 12, 31, 12, 0, tzinfo=dt.timezone.utc)
        projects = [{"id": "p1", "name": "Alpha"}]
        tasks = [
            {
                "id": "t1",
                "project_id": "p1",
                "title": "Ship release",
                "link_url": "https://github.com/example/repo/pull/42",
                "body": "Notes https://docs.example.com/guide.md bad javascript:alert(1) file:///etc/passwd",
                "notes": [{"body": "Shot https://cdn.example.com/demo.png and https://github.com/example/repo/pull/42"}],
                "updated_at": "2026-12-30T10:00:00Z",
            },
            {
                "id": "t2",
                "project_id": "p1",
                "title": "Older task",
                "link_url": "https://youtu.be/dQw4w9WgXcQ",
                "updated_at": "2026-12-10T10:00:00Z",
            },
        ]
        res14 = artifacts.collect_artifacts(projects, tasks, days=14, now=now)
        self.assertEqual(res14["count"], 3)
        self.assertEqual(res14["counts"]["pr"], 1)
        self.assertEqual(res14["counts"]["doc"], 1)
        self.assertEqual(res14["counts"]["image"], 1)
        self.assertFalse(res14["local_files"]["available"])
        urls14 = [item["url"] for item in res14["items"]]
        self.assertFalse(any(u.startswith(("javascript:", "file:")) for u in urls14))

        res30 = artifacts.collect_artifacts(projects, tasks, days=30, now=now)
        self.assertEqual(res30["count"], 4)
        self.assertEqual(res30["counts"]["video"], 1)

        with self.assertRaises(ValueError):
            artifacts.collect_artifacts(projects, tasks, days=7, now=now)


class TestFoundryDynamicSort(unittest.TestCase):
    def test_dependency_chains_stay_contiguous_and_urgency_lifts(self) -> None:
        script = r"""
const fs = require('fs');
const code = fs.readFileSync(process.argv[1], 'utf8');
const fn = new Function(code + '; return globalThis.FoundryLive;');
const fl = fn();
const nodes = [
  { id: 'c1', title: 'C1', lane: 'waiting', mark: 'Queued', after: [], due: '2027-01-10' },
  { id: 'a1', title: 'A1', lane: 'waiting', mark: 'Queued', after: [], due: '2027-01-05' },
  { id: 'a2', title: 'A2', lane: 'waiting', mark: 'Queued', after: ['a1'], due: '2027-01-12' },
  { id: 'b1', title: 'B1', lane: 'build', mark: '', after: [], due: '' },
  { id: 'n1', title: 'N1', lane: 'review', mark: 'Needs you', after: [], due: '' },
];
const ordered = fl.orderBandNodes(nodes).map(n => n.id);
console.log(JSON.stringify(ordered));
"""
        js_path = ROOT / "roomdeck" / "static" / "foundry-live.js"
        out = subprocess.check_output(["node", "-e", script, str(js_path)], text=True)
        ordered = json.loads(out)
        self.assertEqual(ordered[0], "n1")
        self.assertEqual(ordered[1], "b1")
        self.assertEqual(ordered[2:4], ["a1", "a2"])
        self.assertEqual(ordered[4], "c1")


if __name__ == "__main__":
    unittest.main()
