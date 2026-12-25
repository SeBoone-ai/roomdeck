"""Guardrail test: runtime UI and server files stay English-only outside explicit input/bilingual allowlists."""

from __future__ import annotations

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
JP_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff]")

# Intentionally bilingual onboarding pages (shipped with EN/JA toggle).
BILINGUAL_FILES = {
    "roomdeck/static/try.html",
    "roomdeck/static/tasks.html",
    "roomdeck/static/tasks.js",
}

# Narrow regex/character-class lines that intentionally match Japanese user/AI input or CJK punctuation.
ALLOWLIST_PATTERNS = {
    "roomdeck/static/display.js": [
        r"const WIDE =",
        r"const URL_END_PUNCT_RE =",
    ],
    "roomdeck/static/room-ui.js": [
        r"while \(s\.length > 8 && /\[",
        r"is-bullet",
        r"return /\\\(Recommended\\\)",
    ],
    "roomdeck/static/chat.js": [
        r"const isRec = /",
    ],
    "roomdeck/static/deck.js": [
        r"const q = \(a\.text \|\| ''\)\.trim\(\)\.replace\(",
        r"const isRec = /",
    ],
}


class NoJapaneseRuntimeTests(unittest.TestCase):
    def test_runtime_files_contain_no_unlisted_japanese(self):
        violations = []
        for path in sorted((ROOT / "roomdeck").rglob("*")):
            if not path.is_file() or path.suffix not in {".py", ".js", ".html", ".css"}:
                continue
            rel = path.relative_to(ROOT).as_posix()
            if rel in BILINGUAL_FILES:
                continue
            allowed = [re.compile(pat) for pat in ALLOWLIST_PATTERNS.get(rel, [])]
            for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if not JP_RE.search(line):
                    continue
                if any(pat.search(line) for pat in allowed):
                    continue
                violations.append(f"{rel}:{lineno}: {line.strip()}")
        self.assertEqual(violations, [], "Unexpected Japanese strings in runtime files:\n" + "\n".join(violations))


if __name__ == "__main__":
    unittest.main()
