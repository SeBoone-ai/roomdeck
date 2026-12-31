from datetime import datetime, timedelta, timezone
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from roomdeck.board import SCHEMA_VERSION, links, reader, store


class TestV070DatesAndLinks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db = self.root / "board.sqlite3"

    def tearDown(self):
        self.tmp.cleanup()

    def test_fresh_db_keeps_user_version_1_and_creates_task_dates(self):
        t = store.create_task("Ship v0.7", due_date="2027-01-05", path=self.db)
        self.assertEqual(t["due_date"], "2027-01-05")
        self.assertEqual(t["done_at"], "")
        self.assertFalse(t["done_estimated"])
        conn = sqlite3.connect(str(self.db))
        try:
            ver = conn.execute("PRAGMA user_version").fetchone()[0]
            self.assertEqual(ver, SCHEMA_VERSION)
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            self.assertIn("task_dates", tables)
        finally:
            conn.close()

    def test_bad_due_date_rejected(self):
        with self.assertRaises(store.BoardError):
            store.create_task("Bad format", due_date="2027/01/05", path=self.db)
        with self.assertRaises(store.BoardError):
            store.create_task("Bad calendar day", due_date="2027-02-30", path=self.db)

    def test_v060_upgrade_makes_one_backup_and_reader_works_without_task_dates(self):
        conn = sqlite3.connect(str(self.db))
        try:
            conn.executescript(
                """
                CREATE TABLE projects (id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', work_dir TEXT NOT NULL DEFAULT '', archived INTEGER NOT NULL DEFAULT 0, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
                CREATE TABLE tasks (id TEXT PRIMARY KEY, project_id TEXT, parent_id TEXT, title TEXT NOT NULL, body TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'open', priority INTEGER NOT NULL DEFAULT 2, waiting_on TEXT NOT NULL DEFAULT '', done_criteria TEXT NOT NULL DEFAULT '', remaining_json TEXT NOT NULL DEFAULT '[]', work_dir TEXT NOT NULL DEFAULT '', link_url TEXT NOT NULL DEFAULT '', room_name TEXT NOT NULL DEFAULT '', version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
                CREATE TABLE notes (id TEXT PRIMARY KEY, task_id TEXT NOT NULL, body TEXT NOT NULL, created_at TEXT NOT NULL);
                CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT, entity_type TEXT NOT NULL, entity_id TEXT NOT NULL, action TEXT NOT NULL, detail_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL);
                PRAGMA user_version = 1;
                """
            )
            now = "2026-12-31T10:00:00Z"
            conn.execute(
                "INSERT INTO projects VALUES ('proj_1', 'Alpha', '', '', 0, 1, ?, ?)",
                (now, now),
            )
            conn.execute(
                "INSERT INTO tasks VALUES ('task_1', 'proj_1', NULL, 'Open item', '', 'waiting', 2, 'Alice', '', '[]', '', '', '', 1, ?, ?)",
                (now, now),
            )
            conn.execute(
                "INSERT INTO tasks VALUES ('task_done', 'proj_1', NULL, 'Old done', '', 'done', 2, '', '', '[]', '', '', '', 2, ?, ?)",
                (now, now),
            )
            conn.execute(
                "INSERT INTO events (entity_type, entity_id, action, detail_json, created_at) VALUES ('task', 'task_done', 'update', ?, ?)",
                (json.dumps({"fields": ["status", "updated_at", "version"]}), "2026-12-31T09:00:00Z"),
            )
            conn.commit()
        finally:
            conn.close()

        # Read-only reader works BEFORE task_dates exists
        snap = reader.read_board(path=self.db, enabled=True, now=datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc))
        self.assertEqual(snap["status"], "ok")
        self.assertEqual(len(snap["tasks"]), 1)
        self.assertEqual(snap["tasks"][0]["waiting_on"], "Alice")
        self.assertEqual(snap["tasks"][0]["due_date"], "")
        self.assertEqual(snap["done_counts"], {"proj_1": 1})
        self.assertEqual(len(snap["done"]), 1)
        self.assertTrue(snap["done"][0]["estimated"])
        self.assertEqual(snap["done"][0]["done_at"], "2026-12-31T09:00:00Z")

        # First write-capable open backs up once and adds task_dates
        tasks = store.list_tasks(path=self.db)
        self.assertEqual(len(tasks), 2)
        backups = list((self.root / "backups").glob("board-*.sqlite3"))
        self.assertEqual(len(backups), 1)
        store.list_tasks(path=self.db)
        self.assertEqual(len(list((self.root / "backups").glob("board-*.sqlite3"))), 1)

    def test_done_at_lifecycle_and_rollback_estimate(self):
        t = store.create_task("Task A", path=self.db)
        v1 = t["version"]
        t = store.update_task(t["id"], {"due_date": "2027-02-01"}, expected_version=v1, path=self.db)
        self.assertEqual(t["version"], v1 + 1)
        self.assertEqual(t["due_date"], "2027-02-01")
        with self.assertRaises(store.ConflictError):
            store.update_task(t["id"], {"due_date": "2027-02-02"}, expected_version=v1, path=self.db)

        t = store.update_task(t["id"], {"status": "done"}, path=self.db)
        first_done_at = t["done_at"]
        self.assertTrue(first_done_at)
        self.assertFalse(t["done_estimated"])

        # Title edit / unchanged status keeps done_at untouched
        t2 = store.update_task(t["id"], {"title": "Task A edited", "status": "done"}, path=self.db)
        self.assertEqual(t2["done_at"], first_done_at)
        self.assertFalse(t2["done_estimated"])

        # Simulate a v0.6.0 rollback write that mentions status without from/to after done_at
        later = (datetime.now(timezone.utc) + timedelta(seconds=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
        conn = sqlite3.connect(str(self.db))
        try:
            conn.execute(
                "INSERT INTO events (entity_type, entity_id, action, detail_json, created_at) VALUES ('task', ?, 'update', ?, ?)",
                (t["id"], json.dumps({"fields": ["status", "updated_at", "version"]}), later),
            )
            conn.commit()
        finally:
            conn.close()
        rolled = store.get_task(t["id"], path=self.db)
        self.assertTrue(rolled["done_estimated"])

        # Reopen clears done_at
        reopened = store.update_task(t["id"], {"status": "open"}, path=self.db)
        self.assertEqual(reopened["done_at"], "")
        self.assertFalse(reopened["done_estimated"])

    def test_reader_done_cap_and_counts(self):
        p = store.create_project("Proj", path=self.db)
        for i in range(35):
            t = store.create_task(f"Done {i}", project_id=p["id"], status="done", path=self.db)
            ts = (datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc) - timedelta(days=i)).strftime("%Y-%m-%dT%H:%M:%SZ")
            conn = sqlite3.connect(str(self.db))
            try:
                conn.execute("UPDATE task_dates SET done_at = ? WHERE task_id = ?", (ts, t["id"]))
                conn.commit()
            finally:
                conn.close()
        snap = reader.read_board(path=self.db, enabled=True, now=datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc))
        self.assertEqual(snap["done_counts"], {p["id"]: 35})
        self.assertEqual(len(snap["done"]), 15)  # days 0..14 inclusive within 14d cutoff

    def test_links_task_of_jobs_of_task_and_after(self):
        tasks = [
            {"id": "task_a", "project_id": "proj_1", "status": "open", "updated_at": "2026-12-31T10:00:00Z"},
            {"id": "task_b", "project_id": "proj_1", "status": "open", "updated_at": "2026-12-31T10:00:00Z"},
            {"id": "task_c", "project_id": "proj_1", "status": "open", "updated_at": "2026-12-31T10:00:00Z"},
        ]
        jobs = {
            "job_prev": {"board_task": "task_a", "released": True, "room": "room-1", "at": 100},
            "job_b": {"board_task": "task_b", "room": "room-2", "at": 200, "after": ["job_prev", "task_b", "unknown"]},
            "rev-job_b": {"board_task": "task_b", "room": "room-3", "at": 210},
            "job_held": {"board_task": "task_c", "released": True, "state": "hold", "room": "room-4", "at": 220},
        }
        self.assertEqual(links.task_of("task_a", jobs, tasks), "task_a")
        self.assertEqual(links.task_of("job_prev", jobs, tasks), "task_a")
        self.assertEqual(links.task_of("missing", jobs, tasks), "")
        self.assertEqual(links.after_tasks("task_b", jobs, tasks), ["task_a"])

        held_jobs = links.jobs_of_task("task_c", jobs, include_held=True)
        self.assertEqual(len(held_jobs), 1)
        self.assertEqual(held_jobs[0][0], "job_held")
        self.assertEqual(links.jobs_of_task("task_c", jobs, include_held=False), [])

        live_rooms = [
            {"name": "room-2", "created": 150},
            {"name": "room-3", "created": 150},
            {"name": "room-4", "created": 150},
        ]
        resolved = links.resolve_room_links(live_rooms, jobs, tasks, {"proj_1": {"id": "proj_1"}})
        self.assertEqual(resolved["room-2"]["job"], "job_b")
        self.assertEqual(resolved["room-3"]["job"], "rev-job_b")
        self.assertNotIn("room-4", resolved)  # held job is excluded from live room links


if __name__ == "__main__":
    unittest.main()
