import http.client
import json
import threading
import unittest
from unittest import mock

from roomdeck import room, server


class TestV070EmbedsAndRefs(unittest.TestCase):
    def setUp(self):
        self.httpd = server.DeckHTTPServer(("127.0.0.1", 0), server.Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)

    def _get(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request("GET", path, headers={"Host": f"127.0.0.1:{self.port}"})
            resp = conn.getresponse()
            body = resp.read()
            return resp.status, dict(resp.getheaders()), body
        finally:
            conn.close()

    def _post(self, path, payload):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            data = json.dumps(payload).encode("utf-8")
            conn.request(
                "POST",
                path,
                body=data,
                headers={
                    "Host": f"127.0.0.1:{self.port}",
                    "Origin": f"http://127.0.0.1:{self.port}",
                    "Content-Type": "application/json",
                },
            )
            resp = conn.getresponse()
            body = json.loads(resp.read().decode("utf-8"))
            return resp.status, body
        finally:
            conn.close()

    def test_embed_frame_headers(self):
        for path in ("/?embed=room", "/?embed=remind", "/?embed=room&room=room-1&ref=0123456789ab"):
            st, hdrs, _ = self._get(path)
            self.assertEqual(st, 200, path)
            self.assertEqual(hdrs.get("X-Frame-Options"), "SAMEORIGIN", path)
            self.assertEqual(hdrs.get("Content-Security-Policy"), "frame-ancestors 'self'", path)

        for path in ("/", "/?embed=1", "/?embed=other"):
            st, hdrs, _ = self._get(path)
            self.assertEqual(st, 200, path)
            self.assertEqual(hdrs.get("X-Frame-Options"), "DENY", path)
            self.assertEqual(hdrs.get("Content-Security-Policy"), "frame-ancestors 'none'", path)

    def test_board_and_foundry_csp_allow_self_frames_only(self):
        with mock.patch.object(server, "board_enabled", return_value=True), \
             mock.patch.object(server.foundry, "is_enabled", return_value=True):
            for path in ("/board", "/foundry"):
                st, hdrs, _ = self._get(path)
                self.assertEqual(st, 200, path)
                csp = hdrs.get("Content-Security-Policy", "")
                self.assertIn("frame-src 'self'", csp, path)
                self.assertIn("frame-ancestors 'none'", csp, path)

    def test_action_key_and_ref_helpers(self):
        k = server.action_key("secret-command-rm-rf")
        self.assertEqual(len(k), 12)
        self.assertRegex(k, r"^[0-9a-f]{12}$")
        self.assertEqual(server.action_key(""), "")

        fake_id = "$1"
        good_ref = room.room_ref(fake_id)
        with mock.patch.object(server.room, "sessions", return_value=[{"name": "room-1", "id": fake_id, "ref": good_ref}]):
            self.assertTrue(server.room_matches_ref("room-1", good_ref))
            self.assertFalse(server.room_matches_ref("room-1", "000000000000"))
            self.assertFalse(server.room_matches_ref("room-1", "bad"))
            self.assertFalse(server.room_matches_ref("room-2", good_ref))

        self.assertEqual(
            server.parse_stream_refs("room-1:aaaaaaaaaaaa,room-2:bbbbbbbbbbbb", "", ["room-1", "room-2"]),
            {"room-1": "aaaaaaaaaaaa", "room-2": "bbbbbbbbbbbb"},
        )
        self.assertEqual(
            server.parse_stream_refs("", "cccccccccccc", ["room-1"]),
            {"room-1": "cccccccccccc"},
        )

    def test_history_and_embed_writes_reject_stale_ref_or_missing_id(self):
        with mock.patch.object(server.room, "sessions", return_value=[{"name": "room-1", "id": "$2", "ref": room.room_ref("$2")}]):
            st, hdrs, body = self._get("/api/history?room=room-1&ref=000000000000")
            self.assertEqual(st, 409)
            self.assertTrue(json.loads(body.decode("utf-8")).get("gone"))

        with mock.patch.object(server, "ALLOWED_ORIGINS", {f"http://127.0.0.1:{self.port}"}):
            for path in ("/api/submit", "/api/chat/respond"):
                st, body = self._post(path, {"room": "room-1", "embed": True, "ref": "0123456789ab", "text": "hi"})
                self.assertEqual(st, 409, path)
                self.assertIn("identity", body.get("error", "").lower())

    def test_stream_ref_mismatch_emits_gone_without_claiming(self):
        with mock.patch.object(server.room, "sessions", return_value=[{"name": "room-1", "id": "$9", "ref": room.room_ref("$9")}]), \
             mock.patch.object(server, "take_rooms") as mock_take:
            st, hdrs, body = self._get("/api/stream?rooms=room-1&ref=000000000000&claim=room-1")
            self.assertEqual(st, 200)
            text = body.decode("utf-8")
            self.assertIn("event: gone", text)
            mock_take.assert_not_called()

    def test_chat_stream_ref_mismatch_emits_gone(self):
        with mock.patch.object(server.room, "sessions", return_value=[{"name": "room-1", "id": "$9", "ref": room.room_ref("$9")}]), \
             mock.patch.object(server.chat, "bind_info") as mock_bind:
            st, hdrs, body = self._get("/api/chat/stream?room=room-1&ref=000000000000")
            self.assertEqual(st, 200)
            text = body.decode("utf-8")
            self.assertIn("event: gone", text)
            mock_bind.assert_not_called()


if __name__ == "__main__":
    unittest.main()
