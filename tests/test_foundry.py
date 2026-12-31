"""Unit and HTTP integration tests for the opt-in RoomDeck Foundry view."""
from __future__ import annotations

import http.client
import json
import os
import pathlib
import sqlite3
import stat
import sys
import tempfile
import threading
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import install  # noqa: E402
from roomdeck import foundry, room, server, topics  # noqa: E402
from roomdeck.board import api as board_api, reader as board_reader, store as board_store  # noqa: E402


def _make_server(host: str = "127.0.0.1"):
    srv = server.DeckHTTPServer((host, 0), server.Handler)
    port = srv.server_address[1]
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    return srv, port


def _http_get(port: int, path: str, headers: dict[str, str] | None = None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.putrequest("GET", path, skip_host=True, skip_accept_encoding=True)
        hdrs = headers if headers is not None else {"Host": f"127.0.0.1:{port}"}
        if isinstance(hdrs, list):
            for k, v in hdrs:
                conn.putheader(k, v)
        else:
            for k, v in hdrs.items():
                conn.putheader(k, v)
        conn.endheaders()
        res = conn.getresponse()
        body = res.read()
        return res.status, dict(res.getheaders()), body
    finally:
        conn.close()


class FoundryUnitTests(unittest.TestCase):
    def test_disabled_by_default_and_strict_bool(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = pathlib.Path(tmp) / "state"
            cfg = pathlib.Path(tmp) / "config.json"
            for raw_cfg in ({}, {"foundry": {}}, {"foundry": {"enabled": False}}, {"foundry": {"enabled": "true"}}, {"foundry": {"enabled": 1}}):
                cfg.write_text(json.dumps(raw_cfg), encoding="utf-8")
                with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state_dir), "ROOMDECK_CONFIG": str(cfg)}):
                    self.assertFalse(foundry.is_enabled(), f"Expected disabled for {raw_cfg!r}")
                    self.assertFalse((state_dir / "taskboard" / "board.sqlite3").exists())

            cfg.write_text(json.dumps({"foundry": {"enabled": True}}), encoding="utf-8")
            with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state_dir), "ROOMDECK_CONFIG": str(cfg)}):
                self.assertTrue(foundry.is_enabled())

    def test_payload_allowlist_and_zero_leakage(self):
        now = 2000000000.0
        rows = [
            {
                "name": "main",
                "id": "SECRET_MAIN_ID",
                "created": "2000000000",
                "room": True,
                "state": "input",
                "cwd": "/secret/path/main",
                "summary": "SECRET_MAIN_SUMMARY",
            },
            {
                "name": "conductor",
                "id": "SECRET_COND_ID",
                "created": "2000000000",
                "room": True,
                "state": "working",
                "cwd": "/secret/path/cond",
                "summary": "SECRET_COND_SUMMARY",
            },
            {
                "name": "room-1",
                "id": "SECRET_ROOM_ID",
                "created": "2000000000",
                "room": True,
                "state": "approval",
                "client": "codex",
                "label": "A" * 120,
                "model": "gpt-test",
                "effort": "medium",
                "cwd": "/secret/cwd/marker",
                "summary": "SECRET_SUMMARY_MARKER",
                "pendingAction": {
                    "kind": "permission_approval",
                    "command": "rm -rf /SECRET_COMMAND_MARKER",
                    "summary": "SECRET_ACTION_SUMMARY",
                },
            },
        ]
        asks = [
            {
                "id": "ask-1111",
                "kind": "ask",
                "room": "room-1",
                "text": "Q" * 200,
                "artifact": "/SECRET_ARTIFACT_MARKER",
                "detail": "SECRET_DETAIL_MARKER",
                "yes": "SECRET_YES_MARKER",
                "no": "SECRET_NO_MARKER",
            }
        ]
        payload = foundry.build_payload(rows, asks, {"status": "off", "projects": [], "tasks": []}, {}, now=now)
        self.assertEqual(set(payload.keys()), {"at", "taskboard", "you", "conductor", "projects", "projectRooms", "rooms", "reminds", "flow"})
        self.assertEqual(set(payload["flow"].keys()), {"nodes", "done", "cols", "more"})
        self.assertEqual(set(payload["you"].keys()), {"room", "running", "state", "ref"})
        self.assertEqual(set(payload["conductor"].keys()), {"shown", "running", "state", "ref"})
        self.assertEqual(len(payload["you"]["ref"]), 12)
        self.assertEqual(len(payload["conductor"]["ref"]), 12)
        self.assertEqual(len(payload["rooms"]), 1)
        self.assertEqual(set(payload["rooms"][0].keys()), {"name", "ref", "title", "state", "client", "model", "effort", "project", "task"})
        self.assertLessEqual(len(payload["rooms"][0]["title"]), 80)

        serialized = json.dumps(payload)
        for marker in (
            "SECRET_MAIN_ID",
            "SECRET_COND_ID",
            "SECRET_ROOM_ID",
            "/secret/cwd/marker",
            "SECRET_SUMMARY_MARKER",
            "SECRET_COMMAND_MARKER",
            "SECRET_ACTION_SUMMARY",
            "SECRET_ARTIFACT_MARKER",
            "SECRET_DETAIL_MARKER",
            "SECRET_YES_MARKER",
            "SECRET_NO_MARKER",
        ):
            self.assertNotIn(marker, serialized)

        # Approval text must stay generic
        approvals = [r for r in payload["reminds"] if r["kind"] == "approval"]
        self.assertEqual(len(approvals), 1)
        self.assertEqual(approvals[0]["text"], "Waiting for approval")

    def test_remind_rules_exact_parity(self):
        rows = [
            {
                "name": "main",
                "id": "m1",
                "created": "2000000000",
                "room": True,
                "state": "approval",
                "pendingAction": {"kind": "permission_approval", "command": "echo secret"},
            },
            {
                "name": "conductor",
                "id": "c1",
                "created": "2000000000",
                "room": True,
                "state": "approval",
                "pendingAction": {
                    "kind": "question",
                    "name": "AskUserQuestion",
                    "questions": [{"question": "Pick one?", "multiSelect": False, "options": [{"label": "A"}, {"label": "B"}]}],
                },
            },
            {
                "name": "watch",
                "id": "w1",
                "created": "2000000000",
                "room": True,
                "state": "approval",
                "pendingAction": {"kind": "permission_approval"},
            },
            {
                "name": "room-1",
                "id": "r1",
                "created": "2000000000",
                "room": True,
                "state": "working",
                "pendingAction": {
                    "kind": "question",
                    "name": "UnknownTool",
                    "questions": [{"question": "Nope", "multiSelect": False, "options": [{"label": "A"}, {"label": "B"}]}],
                },
            },
            {
                "name": "room-2",
                "id": "r2",
                "created": "2000000000",
                "room": True,
                "state": "working",
                "pendingAction": {
                    "kind": "question",
                    "name": "ask_question",
                    "questions": [{"question": "Too many", "multiSelect": False, "options": [{"label": str(i)} for i in range(5)]}],
                },
            },
        ]
        asks = [
            {"id": "ask-0001", "kind": "ask", "room": "room-9", "text": "Closed room ask"},
            {"id": "ask-0002", "kind": "notice", "room": "main", "text": "Notice ignored"},
            {"id": "ask-0003", "kind": "proposal", "room": "conductor", "text": "Decision body", "recommend": "Ship v0.5.0?"},
        ]
        payload = foundry.build_payload(rows, asks, {"status": "off", "projects": [], "tasks": []}, {})
        reminds = payload["reminds"]

        # Expected:
        # 1. ask-0001 (question, closed room)
        # 2. main (approval)
        # 3. conductor (question, beats approval -> 1 entry)
        # 4. ask-0003 (decision)
        # Excluded: watch, room-1 (unknown tool), room-2 (5 options), ask-0002 (notice)
        self.assertEqual(len(reminds), 4)
        kinds_rooms = {(r["kind"], r["room"], r["id"]) for r in reminds}
        self.assertIn(("question", "room-9", "ask-0001"), kinds_rooms)
        self.assertIn(("approval", "main", ""), kinds_rooms)
        self.assertIn(("question", "conductor", ""), kinds_rooms)
        self.assertIn(("decision", "conductor", "ask-0003"), kinds_rooms)
        closed_ask = next(r for r in reminds if r["id"] == "ask-0001")
        self.assertEqual(closed_ask["ref"], "")

    def test_zero_rooms_and_conductor_absent(self):
        payload = foundry.build_payload([], [], {"status": "ok", "projects": [], "tasks": []}, {})
        self.assertFalse(payload["you"]["running"])
        self.assertEqual(payload["you"]["ref"], "")
        self.assertFalse(payload["conductor"]["shown"])
        self.assertFalse(payload["conductor"]["running"])
        self.assertEqual(payload["conductor"]["ref"], "")
        self.assertEqual(payload["rooms"], [])
        self.assertEqual(payload["projects"], [])

        # Conductor shown if unreleased job exists even when conductor room is not running
        payload2 = foundry.build_payload([], [], {"status": "ok", "projects": [], "tasks": []}, {"JOB-1": {"room": "room-1"}})
        self.assertTrue(payload2["conductor"]["shown"])
        self.assertFalse(payload2["conductor"]["running"])

    def test_board_reader_modes_and_immutability(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = pathlib.Path(tmp)
            self.assertEqual(board_reader.read_board(path=base / "missing.sqlite3", enabled=False)["status"], "off")

            missing = base / "nope" / "board.sqlite3"
            res_missing = board_reader.read_board(path=missing, enabled=True)
            self.assertEqual(res_missing, {"status": "ok", "projects": [], "tasks": [], "done": [], "done_counts": {}})
            self.assertFalse(missing.parent.exists())

            empty_file = base / "empty.sqlite3"
            empty_file.write_bytes(b"")
            self.assertEqual(board_reader.read_board(path=empty_file, enabled=True)["status"], "error")

            bad_file = base / "corrupt.sqlite3"
            bad_file.write_bytes(b"not a sqlite database")
            self.assertEqual(board_reader.read_board(path=bad_file, enabled=True)["status"], "error")

            for ver in (0, 2, 99):
                ver_db = base / f"v{ver}.sqlite3"
                conn = sqlite3.connect(str(ver_db))
                conn.execute(f"PRAGMA user_version = {ver}")
                conn.commit()
                conn.close()
                self.assertEqual(board_reader.read_board(path=ver_db, enabled=True)["status"], "error")

            # Valid DB: verify mode, user_version, schema, and rows unchanged after read
            good = base / "good" / "board.sqlite3"
            proj = board_store.create_project("Website", path=good)
            task = board_store.create_task("Fix header", project_id=proj["id"], path=good)
            mode_before = stat.S_IMODE(good.stat().st_mode)
            conn = sqlite3.connect(str(good))
            ver_before = conn.execute("PRAGMA user_version").fetchone()[0]
            schema_before = conn.execute("SELECT sql FROM sqlite_master ORDER BY name").fetchall()
            rows_before = conn.execute("SELECT * FROM tasks ORDER BY id").fetchall()
            conn.close()

            res_good = board_reader.read_board(path=good, enabled=True)
            self.assertEqual(res_good["status"], "ok")
            self.assertEqual([p["id"] for p in res_good["projects"]], [proj["id"]])
            self.assertEqual([t["id"] for t in res_good["tasks"]], [task["id"]])

            self.assertEqual(stat.S_IMODE(good.stat().st_mode), mode_before)
            conn = sqlite3.connect(str(good))
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], ver_before)
            self.assertEqual(conn.execute("SELECT sql FROM sqlite_master ORDER BY name").fetchall(), schema_before)
            self.assertEqual(conn.execute("SELECT * FROM tasks ORDER BY id").fetchall(), rows_before)
            conn.close()

    def test_project_rooms_states_zero_leak_and_links(self):
        now = 2000000100.0
        pid_awake = "proj_aaaaaaaaaaaa"
        pid_starting = "proj_bbbbbbbbbbbb"
        pid_setup = "proj_cccccccccccc"
        pid_resting = "proj_dddddddddddd"
        board_data = {
            "status": "ok",
            "projects": [
                {"id": pid_awake, "name": "Alpha", "archived": False},
                {"id": pid_starting, "name": "Beta", "archived": False},
                {"id": pid_setup, "name": "Gamma", "archived": False},
                {"id": pid_resting, "name": "Delta", "archived": False},
            ],
            "tasks": [],
        }
        rows = [
            {"name": "pj-aaaaaaaaaaaa", "id": "PA_ID", "created": "2000000090", "room": True, "state": "working"},
            {"name": "pj-bbbbbbbbbbbb", "id": "PB_ID", "created": "2000000090", "room": True, "state": "input"},
            {"name": "pj-cccccccccccc", "id": "PC_ID", "created": "2000000000", "room": True, "state": "input"},
            {"name": "room-1", "id": "W1_ID", "created": "2000000090", "room": True, "state": "working"},
        ]
        jobs = {
            "job-live": {"room": "room-1", "at": 2000000095, "project": pid_resting},
            "job-hold": {"room": "room-2", "at": 2000000050, "state": "hold", "project": pid_resting},
        }
        asks = [
            {"id": "ask-pj", "kind": "ask", "room": "pj-aaaaaaaaaaaa", "text": "Need approval for release"},
        ]
        pj_input = [
            {"project": pid_awake, "name": "Alpha", "state": "awake", "client": "claude", "queued": 1, "questions": 1, "handoff": "SECRET_HANDOFF", "work_dir": "/SECRET_DIR", "last_error": "SECRET_ERR"},
            {"project": pid_starting, "name": "Beta", "state": "starting", "client": "codex", "queued": 0, "questions": 0},
            {"project": pid_setup, "name": "Gamma", "state": "starting", "client": "claude", "queued": 0, "questions": 0},
            {"project": pid_resting, "name": "Delta", "state": "resting", "client": "claude", "queued": 0, "questions": 0},
        ]
        payload = foundry.build_payload(rows, asks, board_data, jobs, now=now, project_rooms_data=pj_input)

        # pj-* rooms are never emitted as standalone worker cards
        self.assertEqual([r["name"] for r in payload["rooms"]], ["room-1"])
        # job without task still links worker to job["project"]
        self.assertEqual(payload["rooms"][0]["project"], pid_resting)

        # All 4 projects appear even with 0 open tasks
        self.assertEqual({p["id"] for p in payload["projects"]}, {pid_awake, pid_starting, pid_setup, pid_resting})

        # Remind on pj-aaaaaaaaaaaa maps to Alpha project card
        self.assertEqual(payload["reminds"][0]["project"], pid_awake)

        # Strict allowlist & states
        by_pid = {p["project"]: p for p in payload["projectRooms"]}
        self.assertEqual(by_pid[pid_awake]["state"], "working")
        self.assertEqual(by_pid[pid_starting]["state"], "starting")
        self.assertEqual(by_pid[pid_setup]["state"], "setup")
        self.assertEqual(by_pid[pid_resting]["state"], "resting")
        self.assertEqual(by_pid[pid_resting]["pausedJobs"], 1)
        for item in payload["projectRooms"]:
            self.assertEqual(set(item.keys()), {"project", "name", "ref", "state", "client", "queued", "questions", "pausedJobs"})
        serialized = json.dumps(payload)
        for secret in ("SECRET_HANDOFF", "/SECRET_DIR", "SECRET_ERR"):
            self.assertNotIn(secret, serialized)

    def test_foundry_has_no_post_route(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = pathlib.Path(tmp) / "state"
            cfg_on = pathlib.Path(tmp) / "config-on.json"
            cfg_on.write_text(json.dumps({"foundry": {"enabled": True}}), encoding="utf-8")
            srv, port = _make_server()
            try:
                with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state_dir), "ROOMDECK_CONFIG": str(cfg_on)}), \
                     mock.patch.object(server, "ALLOWED_HOSTS", {"localhost", "127.0.0.1"}), \
                     mock.patch.object(server, "ALLOWED_ORIGINS", {f"http://127.0.0.1:{port}"}), \
                     mock.patch.object(server, "DEVICES", None):
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    conn.request("POST", "/api/foundry", body=b"{}", headers={
                        "Host": f"127.0.0.1:{port}",
                        "Origin": f"http://127.0.0.1:{port}",
                        "Content-Type": "application/json",
                    })
                    res = conn.getresponse()
                    res.read()
                    conn.close()
                    self.assertIn(res.status, (400, 404, 405))
            finally:
                srv.shutdown()
                srv.server_close()

    def test_install_files_include_all_foundry_assets(self):
        required = (
            "roomdeck/foundry.py",
            "roomdeck/board/links.py",
            "roomdeck/board/reader.py",
            "roomdeck/static/foundry.html",
            "roomdeck/static/foundry.css",
            "roomdeck/static/foundry.js",
        )
        for rel in required:
            self.assertIn(rel, install.FILES, f"Missing {rel} in install.FILES")
            self.assertTrue((ROOT / rel).is_file(), f"File does not exist: {rel}")


class FoundryHTTPTests(unittest.TestCase):
    def test_http_routes_csp_static_alias_and_refusal_table(self):
        import ipaddress

        with tempfile.TemporaryDirectory() as tmp:
            state_dir = pathlib.Path(tmp) / "state"
            cfg_off = pathlib.Path(tmp) / "config-off.json"
            cfg_off.write_text(json.dumps({"foundry": {"enabled": False}}), encoding="utf-8")
            cfg_on = pathlib.Path(tmp) / "config-on.json"
            cfg_on.write_text(json.dumps({"foundry": {"enabled": True}, "taskboard": {"enabled": True}}), encoding="utf-8")

            srv, port = _make_server()
            try:
                allowed_hosts = {"localhost", "127.0.0.1"}
                allowed_origins = {f"http://127.0.0.1:{port}"}
                devices_list = {ipaddress.ip_address("198.51.100.10")}

                # OFF: /foundry, /api/foundry, /static/foundry.html all 404
                with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state_dir), "ROOMDECK_CONFIG": str(cfg_off)}), \
                     mock.patch.object(server, "ALLOWED_HOSTS", allowed_hosts), \
                     mock.patch.object(server, "ALLOWED_ORIGINS", allowed_origins), \
                     mock.patch.object(server, "DEVICES", None), \
                     mock.patch.object(server, "room_rows", return_value=[]):
                    server._clear_foundry_cache()
                    for path in ("/foundry", "/api/foundry", "/static/foundry.html"):
                        code, _, _ = _http_get(port, path)
                        self.assertEqual(code, 404, f"Expected 404 for {path} when disabled")

                    # Snapshot & rooms include both flags
                    _, _, snap_body = _http_get(port, "/api/snapshot")
                    snap = json.loads(snap_body)
                    self.assertFalse(snap["foundryEnabled"])
                    self.assertFalse(snap["taskboardEnabled"])

                # ON: /foundry returns 200 with strict CSP; /static/foundry.html STILL 404
                with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state_dir), "ROOMDECK_CONFIG": str(cfg_on)}), \
                     mock.patch.object(server, "ALLOWED_HOSTS", allowed_hosts), \
                     mock.patch.object(server, "ALLOWED_ORIGINS", allowed_origins), \
                     mock.patch.object(server, "DEVICES", None), \
                     mock.patch.object(server, "room_rows", return_value=[]):
                    server._clear_foundry_cache()
                    code, hdrs, body = _http_get(port, "/foundry")
                    self.assertEqual(code, 200)
                    self.assertIn("script-src 'self'", hdrs.get("Content-Security-Policy", ""))
                    self.assertIn("style-src 'self'", hdrs.get("Content-Security-Policy", ""))
                    self.assertIn("frame-ancestors 'none'", hdrs.get("Content-Security-Policy", ""))
                    self.assertIn(b"Foundry", body)

                    alias_code, _, _ = _http_get(port, "/static/foundry.html")
                    self.assertEqual(alias_code, 404)

                    api_code, _, api_body = _http_get(port, "/api/foundry")
                    self.assertEqual(api_code, 200)
                    api_json = json.loads(api_body)
                    self.assertEqual(api_json["taskboard"], "ok")

                    _, _, snap_body = _http_get(port, "/api/snapshot")
                    snap = json.loads(snap_body)
                    self.assertTrue(snap["foundryEnabled"])
                    self.assertTrue(snap["taskboardEnabled"])

                    _, _, rooms_body = _http_get(port, "/api/rooms")
                    rooms_json = json.loads(rooms_body)
                    self.assertTrue(rooms_json["foundryEnabled"])
                    self.assertTrue(rooms_json["taskboardEnabled"])

                # Refusal table: identical on /api/foundry, /api/rooms, /api/asks
                refusal_cases = [
                    ("bad_host", {"Host": "evil.example"}),
                    ("two_hosts", [("Host", "127.0.0.1"), ("Host", "127.0.0.1")]),
                    ("foreign_origin", {"Host": f"127.0.0.1:{port}", "Origin": "https://evil.example"}),
                    ("unlisted_device", {"Host": f"127.0.0.1:{port}", "X-Forwarded-For": "198.51.100.99"}),
                ]
                with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state_dir), "ROOMDECK_CONFIG": str(cfg_on)}), \
                     mock.patch.object(server, "ALLOWED_HOSTS", allowed_hosts), \
                     mock.patch.object(server, "ALLOWED_ORIGINS", allowed_origins), \
                     mock.patch.object(server, "DEVICES", devices_list), \
                     mock.patch.object(server, "room_rows", return_value=[]):
                    server._clear_foundry_cache()
                    for route in ("/api/foundry", "/api/rooms", "/api/asks"):
                        for case_name, hdrs in refusal_cases:
                            code, _, _ = _http_get(port, route, hdrs)
                            self.assertEqual(code, 403, f"Expected 403 for {route} ({case_name}), got {code}")
                        # Controls: direct loopback and listed device
                        ctrl1, _, _ = _http_get(port, route, {"Host": f"127.0.0.1:{port}"})
                        self.assertEqual(ctrl1, 200, f"Expected 200 loopback control for {route}")
                        ctrl2, _, _ = _http_get(port, route, {"Host": f"127.0.0.1:{port}", "X-Forwarded-For": "198.51.100.10"})
                        self.assertEqual(ctrl2, 200, f"Expected 200 listed-device control for {route}")
            finally:
                srv.shutdown()
                srv.server_close()


if __name__ == "__main__":
    unittest.main()
