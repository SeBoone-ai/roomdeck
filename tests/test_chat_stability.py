import json
import pathlib
import sqlite3
import subprocess
import tempfile
import unittest
from unittest import mock

from roomdeck import chat, server

STATIC_DIR = pathlib.Path(__file__).resolve().parents[1] / "roomdeck" / "static"


class ChatStabilityTests(unittest.TestCase):
    def test_deck_http_server_listen_queue_size(self):
        self.assertTrue(hasattr(server, "DeckHTTPServer"))
        self.assertGreaterEqual(server.DeckHTTPServer.request_queue_size, 128)
        self.assertTrue(server.DeckHTTPServer.daemon_threads)

    def test_get_cached_tail_returns_isolated_clone(self):
        with tempfile.TemporaryDirectory() as tmp:
            tpath = pathlib.Path(tmp) / "conv-1.jsonl"
            line1 = json.dumps({"type": "user", "message": {"content": "hello"}}) + "\n"
            tpath.write_text(line1, encoding="utf-8")
            chat._STATUS_CACHE.clear()
            tail_a, backlog_a = chat.get_cached_tail("conv-1", cli="claude", path=tpath)
            tail_b, _ = chat.get_cached_tail("conv-1", cli="claude", path=tpath)
            self.assertIsNotNone(tail_a)
            self.assertIsNotNone(tail_b)
            self.assertIsNot(tail_a, tail_b)
            line2 = json.dumps({"type": "user", "message": {"content": "second"}}) + "\n"
            with tpath.open("a", encoding="utf-8") as fh:
                fh.write(line2)
            # Advancing tail_a must not mutate tail_b or the cached tail.
            ev_a = tail_a.read()
            self.assertEqual([e.get("text") for e in ev_a if e.get("kind") == "user"], ["second"])
            self.assertLess(tail_b.offset, tail_a.offset)
            ev_b = tail_b.read()
            self.assertEqual([e.get("text") for e in ev_b if e.get("kind") == "user"], ["second"])

    def test_subagent_conversations_excluded_from_agy_bind(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = pathlib.Path(tmp)
            db = home / "conversation_summaries.db"
            conn = sqlite3.connect(db)
            conn.execute(
                "CREATE TABLE conversation_summaries "
                "(conversation_id TEXT, parent_conversation_id TEXT, nesting_depth INTEGER)"
            )
            conn.execute("INSERT INTO conversation_summaries VALUES ('conv-main', '', 0)")
            conn.execute("INSERT INTO conversation_summaries VALUES ('conv-sub', 'conv-main', 1)")
            conn.commit()
            conn.close()

            brain = home / "brain"
            for cid, step0 in [
                ("conv-main", {"type": "USER_INPUT", "text": "hi"}),
                ("conv-sub", {"type": "USER_INPUT", "text": "sub"}),
                ("conv-sys", {"type": "SYSTEM_MESSAGE", "text": "agent"}),
            ]:
                p = brain / cid / ".system_generated" / "logs" / "transcript.jsonl"
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(json.dumps(step0) + "\n", encoding="utf-8")

            with mock.patch.object(chat, "agy_home", return_value=home):
                subs = chat._subagent_conversations(["conv-main", "conv-sub", "conv-sys"], home)
            self.assertEqual(subs, {"conv-sub", "conv-sys"})

    def test_chat_scroll_pin_on_compact_shrink_and_resize(self):
        chat_js = str(STATIC_DIR / "chat.js")
        proc = subprocess.run(
            [
                "node",
                "--input-type=module",
                "-e",
                f"""
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

const src = fs.readFileSync({chat_js!r}, 'utf8');
assert.match(src, /ResizeObserver/, 'ResizeObserver missing');
assert.match(src, /_keepPinnedOrSyncLatest/, '_keepPinnedOrSyncLatest missing');

// Verify dist <= 1 check precedes downward scrollTop check so layout shrink stays pinned.
const scrollIdx = src.indexOf("this.log.addEventListener('scroll'");
assert.ok(scrollIdx >= 0);
const snippet = src.slice(scrollIdx, scrollIdx + 500);
const distIdx = snippet.indexOf('dist <= 1');
const ltIdx = snippet.indexOf('this.log.scrollTop < this._lastScrollTop');
assert.ok(distIdx >= 0 && ltIdx >= 0 && distIdx < ltIdx, 'dist <= 1 must be checked before scrollTop < _lastScrollTop');
""",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            self.fail(f"node failed:\n{proc.stdout}\n{proc.stderr}")


if __name__ == "__main__":
    unittest.main()
