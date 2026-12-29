"""Unit tests for v0.4.0 guards (P11-P17, L02, install safety)."""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import install  # noqa: E402
from roomdeck import ask_store, chat, idle_handover, room, server, topics  # noqa: E402


class V040GuardsTests(unittest.TestCase):
    def test_p13_open_conversations_ignores_database_reads(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = pathlib.Path(tmp)
            pres = str(home / "presence" / "11111111-1111-1111-1111-111111111111.lock")
            conv_db = str(home / "conversations" / "22222222-2222-2222-2222-222222222222.db")
            with mock.patch.object(os, "listdir", return_value=["3", "4"]), \
                 mock.patch.object(os, "readlink", side_effect=lambda p: pres if p.endswith("/3") else conv_db):
                found = chat.open_conversations([12345], home)
            self.assertEqual(found, {"11111111-1111-1111-1111-111111111111"})

    def test_p14_codex_enter_pause_threshold(self):
        prof = room.CLI_INPUT_PROFILES["codex"]
        self.assertGreaterEqual(prof["paste_settle_s"], 0.15)
        self.assertGreaterEqual(prof["enter_pause_s"], 0.25)

    def test_p15_record_report_refuses_mismatched_job_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp)
            with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state)}), \
                 mock.patch.object(room, "check_session", return_value="room-1"), \
                 mock.patch.object(topics, "_deliver_line", return_value=True):
                topics.folder().mkdir(parents=True, exist_ok=True)
                (topics.folder() / "traffic").write_text(
                    json.dumps({"JOB-A": {"room": "room-1", "output": "x"}}),
                    encoding="utf-8",
                )
                with self.assertRaises(ValueError):
                    topics.record_report("room-1", "RPT", "JOB-WRONG", "done art=x")
                entry = topics.record_report("room-1", "RPT", "JOB-A", "done art=x")
                self.assertEqual(entry["key"], "JOB-A")

    def test_p15_resolve_resume_dir_uses_git_not_hardcoded_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp) / "myrepo"
            repo.mkdir()
            subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
            gone = repo / "worktrees" / "deleted-branch"
            resolved = topics.resolve_resume_dir(str(gone))
            self.assertEqual(pathlib.Path(resolved).resolve(), repo.resolve())

    def test_p16_idle_handover_detects_real_transcript_timers_via_bind_info(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp)
            claude_log = state / "claude.jsonl"
            claude_log.write_text(
                json.dumps({
                    "type": "assistant",
                    "message": {
                        "content": [{
                            "type": "tool_use",
                            "id": "toolu_1",
                            "name": "CronCreate",
                            "input": {"cron": "*/5 * * * *", "prompt": "check"},
                        }]
                    },
                }) + "\n" + json.dumps({
                    "type": "user",
                    "message": {
                        "content": [{
                            "type": "tool_result",
                            "tool_use_id": "toolu_1",
                            "content": "Scheduled job cron_abc123",
                        }]
                    },
                }) + "\n",
                encoding="utf-8",
            )
            self.assertEqual(
                idle_handover.detect_active_timers_in_transcript("claude", claude_log),
                ["cron_abc123"],
            )

            # After CronDelete with matching id, timer is gone.
            claude_log.write_text(
                claude_log.read_text(encoding="utf-8") + json.dumps({
                    "type": "assistant",
                    "message": {
                        "content": [{
                            "type": "tool_use",
                            "id": "toolu_2",
                            "name": "CronDelete",
                            "input": {"id": "cron_abc123"},
                        }]
                    },
                }) + "\n",
                encoding="utf-8",
            )
            self.assertEqual(
                idle_handover.detect_active_timers_in_transcript("claude", claude_log),
                [],
            )

            # Re-create active agy schedule timer and verify run_pass skips via chat.bind_info (no metadata flag!)
            agy_log = state / "agy.jsonl"
            agy_log.write_text(
                json.dumps({
                    "name": "schedule",
                    "id": "sched-99",
                    "args": {"DurationSeconds": 600, "Prompt": "wake"},
                    "timestamp": 1000.0,
                }) + "\n",
                encoding="utf-8",
            )
            self.assertEqual(
                idle_handover.detect_active_timers_in_transcript("agy", agy_log, now=1100.0),
                ["sched-99"],
            )
            # Expired one-shot timer is not active.
            self.assertEqual(
                idle_handover.detect_active_timers_in_transcript("agy", agy_log, now=2000.0),
                [],
            )

            with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state), "ROOMDECK_IDLE_HANDOVER_CLOSE": "1"}), \
                 mock.patch.object(idle_handover.chat, "bind_info", return_value={"cli": "agy", "path": str(agy_log)}):
                tdir = topics.folder()
                (tdir / "reports").mkdir(parents=True, exist_ok=True)
                (tdir / "traffic").write_text(
                    json.dumps({"J1": {"room": "room-1", "output": "out"}}),
                    encoding="utf-8",
                )
                (tdir / "reports" / "J1-RPT.json").write_text(
                    json.dumps({"summary": "park art=x close=keep"}),
                    encoding="utf-8",
                )
                # Room dict has NO has_active_timer / active_timers / summary flag!
                res = idle_handover.run_pass(
                    [{"name": "room-1", "id": "id1", "idle_s": 9999, "state": "input"}],
                    now=1100.0,
                    dry_run=True,
                )
                self.assertEqual(res["requested"], [])
                self.assertEqual(res["closed"], [])
                self.assertEqual(res["skipped_timers"], ["room-1"])

    def test_p11_folded_room_filter_keeps_working_waiting_open_crashed(self):
        deck_js = (ROOT / "roomdeck/static/deck.js").read_text(encoding="utf-8")
        for needle in (
            "const isAttentionRoom =",
            "grp.id === 'waiting'",
            "shown.has(r.name)",
            "r.state === 'failed'",
            "r.state === 'crashed'",
            "orderedWork.filter(isAttentionRoom)",
        ):
            self.assertIn(needle, deck_js)

    def test_p16_idle_handover_skips_room_with_active_timer(self):
        self.assertTrue(idle_handover.has_active_timer({"has_active_timer": True}))
        self.assertTrue(idle_handover.has_active_timer({"active_timers": ["t1"]}))
        self.assertTrue(idle_handover.has_active_timer({"active_timers": 2}))
        self.assertTrue(idle_handover.has_active_timer({"summary": "wait (timer running)"}))
        self.assertFalse(idle_handover.has_active_timer({"summary": "idle"}))

        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp)
            with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state), "ROOMDECK_IDLE_HANDOVER_CLOSE": "1"}):
                tdir = topics.folder()
                (tdir / "reports").mkdir(parents=True, exist_ok=True)
                (tdir / "traffic").write_text(
                    json.dumps({"J1": {"room": "room-1", "output": "out"}}),
                    encoding="utf-8",
                )
                (tdir / "reports" / "J1-RPT.json").write_text(
                    json.dumps({"summary": "park art=x close=keep"}),
                    encoding="utf-8",
                )
                res = idle_handover.run_pass(
                    [{"name": "room-1", "id": "id1", "idle_s": 9999, "state": "input", "has_active_timer": True}],
                    dry_run=True,
                )
                self.assertEqual(res["requested"], [])
                self.assertEqual(res["closed"], [])

    def test_p17_draft_handoff_wired_in_static_js(self):
        tasks_js = (ROOT / "roomdeck/static/tasks.js").read_text(encoding="utf-8")
        chat_js = (ROOT / "roomdeck/static/chat.js").read_text(encoding="utf-8")
        self.assertIn("sessionStorage.setItem('roomdeck-draft:' + result.room, prompt)", tasks_js)
        self.assertIn("consumePendingDraft(room)", chat_js)
        self.assertIn("!this.input.value.trim()", chat_js)

    def test_l02_verify_dialog_command_and_misclick_guard(self):
        self.assertTrue(server.verify_dialog_command({"command": "pytest -q"}, "pytest -q"))
        self.assertFalse(server.verify_dialog_command({"command": "rm -rf /tmp/foo"}, "pytest -q"))
        self.assertTrue(server.verify_dialog_command({"summary": "Run echo hello"}, "echo hello"))
        chat_js = (ROOT / "roomdeck/static/chat.js").read_text(encoding="utf-8")
        self.assertIn("_actionShownAt", chat_js)
        self.assertIn("< 500", chat_js)

    def test_p12_seen_notices_history_limit_10(self):
        with tempfile.TemporaryDirectory() as tmp:
            asks_file = pathlib.Path(tmp) / "asks.json"
            asks_file.write_text("[]", encoding="utf-8")
            for i in range(13):
                aid = ask_store.submit_notice(
                    {"text": f"notice {i}", "case": f"c{i}", "source_task_id": f"s{i}", "dedup_key": f"d{i}"},
                    path=asks_file,
                )
                self.assertIsNotNone(aid)
                ask_store.drop_ask(aid, path=asks_file)
            seen = ask_store.read_seen_notices(ask_store.seen_notices_path(asks_file))
            self.assertEqual(len(seen), 10)
            self.assertEqual(seen[-1]["text"], "notice 12")
            self.assertEqual(seen[0]["text"], "notice 3")

    def test_install_files_complete_and_launch_env_unchanged(self):
        listed = set(install.FILES)
        for base in (ROOT / "roomdeck", ROOT / "bin"):
            for p in base.rglob("*"):
                if not p.is_file() or "__pycache__" in p.parts or p.suffix == ".pyc":
                    continue
                rel = p.relative_to(ROOT).as_posix()
                self.assertIn(rel, listed, f"Missing from install.FILES: {rel}")
        self.assertEqual(
            install.LAUNCH_ENV,
            (
                "ROOMDECK_PORT", "ROOMDECK_HOST", "ROOMDECK_CONFIG", "ROOMDECK_STATE",
                "ROOMDECK_TMUX_SOCKET", "PATH", "ROOMDECK_LAUNCH_KEY", "ROOMDECK_BUILD_ID",
            ),
        )
        self.assertIn(
            "f3bb02d2e7cc6873adccaed1160b3bebf4e0e5523ab348e8f348d5d6e4874901",
            install.PRIOR_SKILL_HASHES["roomdeck-conductor"],
        )
        self.assertIn(
            "ea925bfff8032ae9af6110ad5f5d6ff3ff042523b40e286956c49c97c8c81a33",
            install.PRIOR_SKILL_HASHES["roomdeck-talk"],
        )
        self.assertIn(
            "9c2493c28dbbb658ff67134d0fc7497469abe1186de03dc1059bf6ef5e6a9602",
            install.PRIOR_SKILL_HASHES["roomdeck-worker"],
        )


if __name__ == "__main__":
    unittest.main()
