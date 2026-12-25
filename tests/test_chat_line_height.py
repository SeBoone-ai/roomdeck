import pathlib
import re
import unittest

SHARED_CSS = pathlib.Path(__file__).resolve().parents[1] / "roomdeck" / "static" / "room-shared.css"


class ChatLineHeightTests(unittest.TestCase):
    def setUp(self):
        self.css = SHARED_CSS.read_text(encoding="utf-8")

    def test_chat_prose_line_height_token_and_targets(self):
        self.assertRegex(self.css, r"--lh-chat:\s*1\.75\s*;")
        self.assertRegex(self.css, r"\.cmsg\.me\s+\.bubble-body\s*\{[^}]*line-height:\s*var\(--lh-chat\)")
        self.assertRegex(self.css, r"\.cmsg\s+\.ctext[^{]*\{[^}]*line-height:\s*var\(--lh-chat\)")

    def test_chat_list_and_block_spacing_widened(self):
        self.assertRegex(self.css, r"\.ctext\s+ul,\s*\.cmsg\s+\.ctext\s+ol\s*\{[^}]*margin:\s*12px\s+0\s+14px")
        self.assertRegex(self.css, r"\.ctext\s+li\s*\{[^}]*margin:\s*5px\s+0")
        self.assertRegex(self.css, r"\.ctext\s+blockquote\s*\{[^}]*margin:\s*14px\s+0")
        self.assertRegex(self.css, r"\.ctext\s+hr\s*\{[^}]*margin:\s*14px\s+0")

    def test_non_prose_elements_keep_compact_line_height(self):
        self.assertRegex(self.css, r"\.ctext\s+table\s*\{[^}]*line-height:\s*1\.45")
        self.assertRegex(self.css, r"\.chat-code-head,\s*\.chat-draft-head\s*\{[^}]*line-height:\s*1\.45")
        self.assertRegex(self.css, r"\.queued-badge,\s*\.answered-badge\s*\{[^}]*line-height:\s*1\.45")
        self.assertRegex(self.css, r"\.chat-code\s+pre\s*\{[^}]*line-height:\s*1\.5")


if __name__ == "__main__":
    unittest.main()
