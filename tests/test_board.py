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
};
let refreshCount = 0;
const ctx = vm.createContext({
  document: {
    hidden: false,
    getElementById: id => nodes[id] || null,
    createElement: tag => ({ tag, className: '', textContent: '', appendChild() {}, append() {} }),
  },
  window: { matchMedia: () => ({ matches: false }) },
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
  location: { assign() {} },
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
        self.assertIn("color: var(--accent-fg, #ffffff);", board_css)
        self.assertIn("color: #93c5fd;", board_css)
        # F4: folded Usage collapses inner #usage and hides resizer
        self.assertIn("#usage-sec.is-folded #usage { height: auto !important;", deck_css)
        self.assertIn("#usage-sec.is-folded + #usage-resizer { display: none; }", deck_css)
        # F5: mobile scrollIntoView + scroll-margin-top
        self.assertIn("detailEl.scrollIntoView(", board_js)
        self.assertIn("scroll-margin-top:", board_css)
        # F6: mobile compact 2-row header
        self.assertIn("display: contents;", board_css)


if __name__ == "__main__":
    unittest.main()
