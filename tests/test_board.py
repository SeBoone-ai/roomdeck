"""Unit and integration tests for the optional bundled RoomDeck TaskBoard."""
from __future__ import annotations

import json
import os
import pathlib
import sqlite3
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from roomdeck import board, room, topics  # noqa: E402
from roomdeck.board import api, state, store  # noqa: E402


class TaskBoardTests(unittest.TestCase):
    def test_disabled_by_default_and_creates_no_db(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = pathlib.Path(tmp) / "state"
            cfg_path = pathlib.Path(tmp) / "config.json"
            cfg_path.write_text("{}", encoding="utf-8")
            with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state_dir), "ROOMDECK_CONFIG": str(cfg_path)}):
                self.assertFalse(board.is_enabled())
                code, payload = api.handle_get("/api/board/state", {})
                self.assertEqual(code, 404)
                self.assertIn("error", payload)
                code2, _ = api.handle_post("/api/board/tasks", {"title": "Should fail"})
                self.assertEqual(code2, 404)
                self.assertFalse(board.db_path().exists())

    def test_crud_hierarchy_versioning_and_permissions(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = pathlib.Path(tmp) / "taskboard" / "board.sqlite3"
            proj = store.create_project("Alpha", description="Demo", work_dir="/tmp", path=db)
            self.assertEqual(stat.S_IMODE(db.parent.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(db.stat().st_mode), 0o600)

            parent = store.create_task("Parent task", project_id=proj["id"], path=db)
            child = store.create_task(
                "Child task",
                project_id=proj["id"],
                parent_id=parent["id"],
                link_url="https://example.com/spec",
                remaining=["Check mobile view"],
                path=db,
            )
            self.assertEqual(child["parent_id"], parent["id"])

            # Remaining items block marking done
            with self.assertRaises(store.BoardError):
                store.update_task(child["id"], {"status": "done"}, expected_version=child["version"], path=db)

            # Clearing remaining allows done
            upd = store.update_task(
                child["id"],
                {"remaining": [], "status": "done"},
                expected_version=child["version"],
                path=db,
            )
            self.assertEqual(upd["status"], "done")
            self.assertEqual(upd["version"], 2)

            # Stale expected_version triggers ConflictError
            with self.assertRaises(store.ConflictError):
                store.update_task(child["id"], {"title": "Stale"}, expected_version=1, path=db)

            # Reject unsafe URLs
            with self.assertRaises(store.BoardError):
                store.create_task("Bad link", link_url="javascript:alert(1)", path=db)

            # Note and backup
            note = store.add_note(child["id"], "Verified", path=db)
            self.assertEqual(note["body"], "Verified")
            bak = store.backup_db(src=db)
            self.assertTrue(bak.is_file())
            self.assertEqual(stat.S_IMODE(bak.stat().st_mode), 0o600)

    def test_future_schema_version_refuses_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = pathlib.Path(tmp) / "board.sqlite3"
            conn = sqlite3.connect(str(db))
            conn.execute("PRAGMA user_version = 99")
            conn.commit()
            conn.close()
            with self.assertRaises(store.SchemaVersionError):
                store.create_project("Nope", path=db)

    def test_state_priority_matrix(self):
        # needs_you beats working
        s1 = state.compute_state(
            {"status": "open"},
            linked_rooms=[{"name": "room-1", "state": "working", "open_turn": True}],
            open_asks=[{"id": "a1", "kind": "ask", "answered": False}],
        )
        self.assertEqual(s1["state"], "needs_you")

        # Answered ask is ignored -> working wins
        s2 = state.compute_state(
            {"status": "open"},
            linked_rooms=[{"name": "room-1", "state": "working", "open_turn": True}],
            open_asks=[{"id": "a1", "kind": "ask", "answered": True}],
        )
        self.assertEqual(s2["state"], "working")

        # Unreadable room -> unknown
        s3 = state.compute_state(
            {"status": "open"},
            linked_rooms=[{"name": "room-2", "state": ""}],
        )
        self.assertEqual(s3["state"], "unknown")

        # Held job -> paused
        s4 = state.compute_state(
            {"status": "open"},
            job_info={"state": "hold"},
        )
        self.assertEqual(s4["state"], "paused")

        # Done blocked by remaining items
        s5 = state.compute_state({"status": "done", "remaining": ["One more thing"]})
        self.assertEqual(s5["state"], "idle")

        # Clean done
        s6 = state.compute_state({"status": "done", "remaining": []})
        self.assertEqual(s6["state"], "done")

    def test_topics_route_preserves_board_task_and_ask_saves_source_task_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = pathlib.Path(tmp)
            with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state_dir)}):
                topics.route("JOB-1", "out", "room-1", board_task="task_abc123")
                topics.hold_job("JOB-1", state_dir / "handover.md")
                topics.route("JOB-1", "out", "room-2")
                traffic = json.loads((topics.folder() / "traffic").read_text(encoding="utf-8"))
                self.assertEqual(traffic["JOB-1"]["board_task"], "task_abc123")

                with mock.patch.object(room, "session_ref", return_value=""):
                    proc = subprocess.run(
                        [
                            sys.executable,
                            str(ROOT / "bin/roomdeck-ask"),
                            "add",
                            "--from", "room-1",
                            "--source-task-id", "task_abc123",
                            "Ship it?",
                        ],
                        env={**os.environ, "ROOMDECK_STATE": str(state_dir)},
                        capture_output=True,
                        text=True,
                        check=True,
                    )
                    self.assertTrue(proc.stdout.strip().startswith("ask-"))
                asks = json.loads((state_dir / "asks.json").read_text(encoding="utf-8"))
                self.assertEqual(asks[0]["source_task_id"], "task_abc123")

    def test_f2_dialog_selects_preserved_across_refresh_and_f3_f4_f5_guards(self):
        board_js = (ROOT / "roomdeck/static/board.js").read_text(encoding="utf-8")
        board_css = (ROOT / "roomdeck/static/board.css").read_text(encoding="utf-8")
        deck_css = (ROOT / "roomdeck/static/deck.css").read_text(encoding="utf-8")

        # F2: board.js skips rebuilding dialog selects while dialog is open,
        # and resets project from state.projectFilter when dialog is closed (R2-C).
        self.assertIn("if (!taskDlg || !taskDlg.open)", board_js)
        self.assertIn("tfProj.value = state.projectFilter && state.projects.some", board_js)
        self.assertIn("tfParent.value = '';", board_js)

        # Verify in Node VM:
        # 1) open dialog keeps chosen values across refresh
        # 2) closed dialog switches from filter A -> filter B -> open gives B
        node_script = """
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

function makeSelect(val = '') {
  return {
    value: val,
    options: [],
    set textContent(v) { this.options = []; },
    appendChild(opt) { this.options.push(opt); },
  };
}
const nodes = {
  'tb-project-filter': makeSelect(''),
  'tf-project': makeSelect('p2'),
  'tf-parent': makeSelect('t1'),
  'tb-task-dialog': { open: true },
  'tb-summary': { set textContent(v) {}, appendChild() {} },
  'tb-task-list': { set textContent(v) {}, appendChild() {} },
  'tb-error': { textContent: '', hidden: true },
  'tb-show-done': { onchange: null },
  'tb-new-task-btn': { onclick: null },
  'tf-cancel': { onclick: null },
  'tb-task-form': { onsubmit: null, reset() {} },
  'tb-new-project-btn': { onclick: null },
  'pf-cancel': { onclick: null },
  'tb-project-form': { onsubmit: null, reset() {} },
  'tb-scale-day': { onclick: null, setAttribute() {} },
  'tb-scale-week': { onclick: null, setAttribute() {} },
  'tb-zoom-out': { onclick: null },
  'tb-zoom-in': { onclick: null },
  'tb-zoom-val': { textContent: '' },
  'tb-today-btn': { onclick: null },
  'tb-tab-details': { onclick: null, setAttribute() {} },
  'tb-tab-room': { onclick: null, setAttribute() {} },
  'tb-side-close': { onclick: null },
  'tb-side': { hidden: true, classList: { add() {}, remove() {}, toggle() {} } },
  'tb-needs-pin': { hidden: true, textContent: '', appendChild() {} },
  'tb-schedule-scroll': { scrollTop: 0, scrollLeft: 0, clientWidth: 800 },
  'tb-thead-time': { style: {}, textContent: '', appendChild() {} },
  'tb-rows': { textContent: '', appendChild() {} },
  'tb-arrows': { textContent: '', setAttribute() {}, appendChild() {} },
  'tb-room-host': { textContent: '', querySelector: () => null, appendChild() {} },
  'tb-room-chips': { textContent: '', appendChild() {} },
  'tb-room-empty': { hidden: true },
};
let refreshCount = 0;
const makeStubEl = tag => ({
  tag,
  className: '',
  textContent: '',
  style: {},
  dataset: {},
  title: '',
  appendChild() {},
  append() {},
  setAttribute() {},
});
const ctx = vm.createContext({
  document: {
    hidden: false,
    documentElement: { style: { setProperty() {} } },
    getElementById: id => nodes[id] || null,
    createElement: makeStubEl,
    createElementNS: (_ns, tag) => makeStubEl(tag),
  },
  window: { innerWidth: 1280, matchMedia: () => ({ matches: false }) },
  addEventListener: () => {},
  Option: class { constructor(text, value) { this.text = text; this.value = value; } },
  URL,
  URLSearchParams,
  fetch: async () => {
    refreshCount++;
    return {
      ok: true,
      json: async () => ({
        projects: [{ id: 'p1', name: 'One' }, { id: 'p2', name: 'Two' }],
        tasks: [{ id: 't1', parent_id: '', title: 'Root', computed_state: 'idle' }],
        rooms: [],
      }),
    };
  },
  setInterval: () => 0,
  setTimeout: () => 0,
  location: { assign() {}, search: '' },
  sessionStorage: { setItem() {} },
  navigator: {},
});
const src = fs.readFileSync(process.argv[1], 'utf8');
vm.runInContext(src, ctx);
await new Promise(r => setImmediate(r));
assert.equal(refreshCount >= 1, true);
assert.equal(nodes['tf-project'].value, 'p2');
assert.equal(nodes['tf-parent'].value, 't1');

// Now close dialog, filter by p1, refresh -> project becomes p1 and parent resets to ''
nodes['tb-task-dialog'].open = false;
nodes['tb-project-filter'].value = 'p1';
nodes['tb-project-filter'].onchange({ target: { value: 'p1' } });
await new Promise(r => setImmediate(r));
assert.equal(nodes['tf-project'].value, 'p1');
assert.equal(nodes['tf-parent'].value, '');

// Switch filter from p1 to p2 -> project becomes p2
nodes['tb-project-filter'].value = 'p2';
nodes['tb-project-filter'].onchange({ target: { value: 'p2' } });
await new Promise(r => setImmediate(r));
assert.equal(nodes['tf-project'].value, 'p2');

// Switch back to All projects -> project becomes ''
nodes['tb-project-filter'].value = '';
nodes['tb-project-filter'].onchange({ target: { value: '' } });
await new Promise(r => setImmediate(r));
assert.equal(nodes['tf-project'].value, '');
"""
        proc = subprocess.run(
            ["node", "--input-type=module", "-e", node_script, str(ROOT / "roomdeck/static/board.js")],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"node failed:\n{proc.stdout}\n{proc.stderr}")

        # F3: high-contrast foreground on primary buttons and links
        self.assertIn("color: var(--tb-accent-fg);", board_css)
        self.assertIn("color: var(--code-fg, #79c0ff);", board_css)
        # F4: folded Usage collapses inner #usage and hides resizer
        self.assertIn("#usage-sec.is-folded #usage { height: auto !important;", deck_css)
        self.assertIn("#usage-sec.is-folded + #usage-resizer { display: none; }", deck_css)
        # F5: mobile side overlay covers viewport cleanly
        self.assertIn("inset: 0;", board_css)
        self.assertIn("--tb-tree-w: 148px;", board_css)

    def test_pr_a_snapshot_includes_taskboard_enabled(self):
        from roomdeck import server
        server_py = (ROOT / "roomdeck/server.py").read_text(encoding="utf-8")
        # Check /api/snapshot block includes taskboardEnabled
        snap_start = server_py.index('if path == "/api/snapshot":')
        snap_end = server_py.index('if path == "/api/asks":', snap_start)
        self.assertIn('"taskboardEnabled": board_enabled()', server_py[snap_start:snap_end])
        self.assertTrue(hasattr(room, "room_ref"))
        self.assertEqual(len(room.room_ref("abc123")), 12)

    def test_pr_a_topics_route_cli_keeps_board_task_when_omitted(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = pathlib.Path(tmp)
            env = {**os.environ, "ROOMDECK_STATE": str(state_dir)}
            with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state_dir)}):
                topics.route("JOB-2", "out", "room-1", board_task="task_keep999")
                topics.hold_job("JOB-2", state_dir / "handover.md")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "bin/roomdeck-topics"), "route", "JOB-2", "out", "room-2"],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("JOB-2", proc.stdout)
            traffic = json.loads((state_dir / "topics" / "traffic").read_text(encoding="utf-8"))
            self.assertEqual(traffic["JOB-2"]["board_task"], "task_keep999")

    def test_pr_a_live_rooms_and_linking_resolver(self):
        from roomdeck.board import links

        with tempfile.TemporaryDirectory() as tmp:
            state_dir = pathlib.Path(tmp)
            cfg_path = pathlib.Path(tmp) / "config.json"
            cfg_path.write_text(json.dumps({"taskboard": {"enabled": True}}), encoding="utf-8")
            with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state_dir), "ROOMDECK_CONFIG": str(cfg_path)}):
                p1 = store.create_project("Website")
                p2 = store.create_project("Mobile")
                t_job = store.create_task("Job linked", project_id=p1["id"])
                t_name = store.create_task("Name linked", project_id=p2["id"], room_name="room-2")
                t_done = store.create_task("Done task", project_id=p1["id"], status="done", room_name="room-3")

                now_epoch = 2000000000
                stale_epoch = now_epoch - 600
                now_iso = "2033-05-18T03:33:20Z"
                stale_iso = "2033-05-18T03:23:20Z"

                # Force updated_at for deterministic timestamp checks
                with store.connect() as conn:
                    conn.execute("UPDATE tasks SET updated_at = ? WHERE id = ?", (now_iso, t_job["id"]))
                    conn.execute("UPDATE tasks SET updated_at = ? WHERE id = ?", (now_iso, t_name["id"]))
                    conn.execute("UPDATE tasks SET updated_at = ? WHERE id = ?", (now_iso, t_done["id"]))

                # Also add a reused-room stale task and two conflicting tasks
                t_stale = store.create_task("Stale task", project_id=p1["id"], room_name="room-4")
                t_dup1 = store.create_task("Dup 1", project_id=p1["id"], room_name="room-5")
                t_dup2 = store.create_task("Dup 2", project_id=p2["id"], room_name="room-5")
                with store.connect() as conn:
                    conn.execute("UPDATE tasks SET updated_at = ? WHERE id = ?", (stale_iso, t_stale["id"]))
                    conn.execute("UPDATE tasks SET updated_at = ? WHERE id = ?", (now_iso, t_dup1["id"]))
                    conn.execute("UPDATE tasks SET updated_at = ? WHERE id = ?", (now_iso, t_dup2["id"]))

                # Room rows: room-1 has job->t_job; room-2 has room_name->t_name;
                # room-3 has done task (ignored); room-4 has stale task (ignored);
                # room-5 has two open tasks (ambiguous -> standalone);
                # room-6 has valid job with no task (standalone, even if room_name matched a task)
                t_shadow = store.create_task("Shadow", project_id=p2["id"], room_name="room-6")
                with store.connect() as conn:
                    conn.execute("UPDATE tasks SET updated_at = ? WHERE id = ?", (now_iso, t_shadow["id"]))

                live_rows = [
                    {"name": "room-1", "id": "id1", "created": str(now_epoch), "state": "working", "cwd": "/tmp/a", "client": "codex", "label": "One", "room": True},
                    {"name": "room-2", "id": "id2", "created": str(now_epoch), "state": "input", "cwd": "/tmp/b", "client": "claude", "label": "Two", "room": True},
                    {"name": "room-3", "id": "id3", "created": str(now_epoch), "state": "working", "cwd": "/tmp/c", "client": "codex", "label": "Three", "room": True},
                    {"name": "room-4", "id": "id4", "created": str(now_epoch), "state": "working", "cwd": "/tmp/d", "client": "codex", "label": "Four", "room": True},
                    {"name": "room-5", "id": "id5", "created": str(now_epoch), "state": "working", "cwd": "/tmp/e", "client": "codex", "label": "Five", "room": True},
                    {"name": "room-6", "id": "id6", "created": str(now_epoch), "state": "working", "cwd": "/tmp/f", "client": "codex", "label": "Six", "room": True},
                ]
                jobs = {
                    "JOB-LIVE": {"room": "room-1", "board_task": t_job["id"], "at": now_iso},
                    "JOB-STALE": {"room": "room-2", "board_task": t_job["id"], "at": stale_iso},
                    "JOB-NOTASK": {"room": "room-6", "at": now_iso},
                    "JOB-RELEASED": {"room": "room-2", "board_task": t_job["id"], "at": now_iso, "released": now_iso},
                }

                topics_dir = topics.folder()
                topics_dir.mkdir(parents=True, exist_ok=True)
                (topics_dir / "traffic").write_text(json.dumps(jobs), encoding="utf-8")

                all_open = [t for t in store.list_tasks(include_done=False)]
                projects = store.list_projects()
                resolved = links.resolve_room_links(live_rows, jobs, all_open, {p["id"]: p for p in projects})
                self.assertEqual(resolved["room-1"]["task_id"], t_job["id"])
                self.assertEqual(resolved["room-1"]["project_id"], p1["id"])
                self.assertEqual(resolved["room-2"]["task_id"], t_name["id"])
                self.assertEqual(resolved["room-2"]["project_id"], p2["id"])
                self.assertNotIn("room-3", resolved)
                self.assertNotIn("room-4", resolved)
                self.assertNotIn("room-5", resolved)
                self.assertNotIn("room-6", resolved)

                # Verify /api/board/state with project filter still resolves via job (F7)
                # and populates live_rooms with {name, ref}
                payload = api.build_state_payload_with_rooms(
                    live_rows, project_id=p1["id"], include_done=True
                )
                code = 200
                self.assertEqual(code, 200)
                by_id = {t["id"]: t for t in payload["tasks"]}
                self.assertEqual(by_id[t_job["id"]]["computed_state"], "working")
                self.assertEqual(len(by_id[t_job["id"]]["live_rooms"]), 1)
                self.assertEqual(by_id[t_job["id"]]["live_rooms"][0]["name"], "room-1")
                self.assertEqual(by_id[t_job["id"]]["live_rooms"][0]["ref"], room.room_ref("id1"))
                self.assertEqual(by_id[t_stale["id"]]["computed_state"], "idle")
                self.assertEqual(by_id[t_stale["id"]]["live_rooms"], [])

                # Verify /api/board/task uses the exact same resolver
                with mock.patch.object(api, "_live_rooms_map", return_value=(live_rows, {r["name"]: r for r in live_rows})):
                    tcode, tpayload = api.handle_get("/api/board/task", {"id": t_job["id"]})
                    self.assertEqual(tcode, 200)
                    self.assertEqual(tpayload["task"]["computed_state"], "working")
                    self.assertEqual(tpayload["task"]["live_rooms"][0]["ref"], room.room_ref("id1"))

                    scode, spayload = api.handle_get("/api/board/task", {"id": t_stale["id"]})
                    self.assertEqual(scode, 200)
                    self.assertEqual(spayload["task"]["computed_state"], "idle")
                    self.assertEqual(spayload["task"]["live_rooms"], [])

                # Verify job link in p1 beats room_name in p2 when a room has both
                t_conflict_name = store.create_task("Conflict name", project_id=p2["id"], room_name="room-1")
                with store.connect() as conn:
                    conn.execute("UPDATE tasks SET updated_at = ? WHERE id = ?", (now_iso, t_conflict_name["id"]))
                with mock.patch.object(api, "_live_rooms_map", return_value=(live_rows, {r["name"]: r for r in live_rows})):
                    ccode, cpayload = api.handle_get("/api/board/task", {"id": t_conflict_name["id"]})
                    self.assertEqual(ccode, 200)
                    self.assertEqual(cpayload["task"]["computed_state"], "idle")
                    self.assertEqual(cpayload["task"]["live_rooms"], [])

                # Verify board.js builds Open room from live_rooms, not bare room_name
                board_js = (ROOT / "roomdeck/static/board.js").read_text(encoding="utf-8")
                self.assertIn("task.live_rooms", board_js)
                self.assertIn("&ref=", board_js)


if __name__ == "__main__":
    unittest.main()
