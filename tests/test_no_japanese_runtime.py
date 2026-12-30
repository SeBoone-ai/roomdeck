"""Guardrail test: runtime UI, server, CLI, skills, and install.py stay English-only outside explicit allowlists."""

from __future__ import annotations

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
JP_RE = re.compile(r"[\u3000-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uff00-\uffef]")
JP_ESCAPE_RE = re.compile(r"\\u(?:30[0-9a-fA-F]{2}|3[4-9a-fA-F][0-9a-fA-F]{2}|[4-9][0-9a-fA-F]{3}|[fF]{2}[0-9a-fA-F]{2})")

# Intentionally bilingual onboarding pages (shipped with EN/JA toggle).
BILINGUAL_FILES = {
    "roomdeck/static/try.html",
    "roomdeck/static/tasks.html",
    "roomdeck/static/tasks.js",
}

# Narrow regex/character-class lines from v0.3.0 that intentionally match Japanese user/AI input or CJK punctuation.
ALLOWLIST_PATTERNS = {
    "roomdeck/chatlog/__init__.py": [
        r"png\|jpe\?g\|gif\|webp",
    ],
    "roomdeck/static/display.js": [
        r"const WIDE =",
        r"const URL_END_PUNCT_RE =",
        r"\[.*[\u3000-\u303f\uff00-\uffef]",
        r"replace\(|split\(|match\(|test\(|re\.|RegExp",
        r"\\u30|\\uff",
    ],
    "roomdeck/static/room-ui.js": [
        r"const CHAT_DOC_RE =",
        r"while \(s\.length > 8 && /\[",
        r"is-bullet",
        r"return /\\\(Recommended\\\)",
        r"replace\(|split\(|match\(|test\(|re\.|RegExp",
        r"\\u30|\\uff",
    ],
    "roomdeck/static/chat.js": [
        r"const isRec = /",
        r"\\u30|\\uff",
    ],
    "roomdeck/static/deck.js": [
        r"const q = \(a\.text \|\| ''\)\.trim\(\)\.replace\(",
        r"const isRec = /",
        r"this\.bigger = el\('button', 'size-btn', '＋'\);",
        r"return `\$\{c\}\u3000\$\{q\}`;",
        r"\\u30|\\uff",
    ],
}

# New v0.4.0+ TaskBoard and Foundry files must have ZERO Japanese characters or escapes (no allowlist entries).
STRICT_NEW_FILES_PREFIXES = (
    "roomdeck/board/",
    "roomdeck/foundry.py",
    "roomdeck/project_rooms.py",
    "roomdeck/roles/",
    "roomdeck/static/board.",
    "roomdeck/static/foundry.",
    "bin/roomdeck-board",
    "bin/roomdeck-project",
)


def _iter_targets():
    for base in (ROOT / "roomdeck", ROOT / "bin", ROOT / "skills"):
        if not base.exists():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            if base.name == "bin" or path.suffix in {".py", ".js", ".html", ".css", ".md"}:
                yield path
    yield ROOT / "install.py"


class NoJapaneseRuntimeTests(unittest.TestCase):
    def test_runtime_files_contain_no_unlisted_japanese(self):
        violations = []
        for path in _iter_targets():
            rel = path.relative_to(ROOT).as_posix()
            if rel in BILINGUAL_FILES:
                continue
            is_strict = rel.startswith(STRICT_NEW_FILES_PREFIXES)
            allowed = [] if is_strict else [re.compile(pat) for pat in ALLOWLIST_PATTERNS.get(rel, [])]
            for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                has_jp = bool(JP_RE.search(line))
                has_esc = bool(JP_ESCAPE_RE.search(line))
                if not has_jp and not has_esc:
                    continue
                if any(pat.search(line) for pat in allowed):
                    continue
                violations.append(f"{rel}:{lineno}: {line.strip()}")
        self.assertEqual(violations, [], "Unexpected Japanese strings/escapes:\n" + "\n".join(violations))


if __name__ == "__main__":
    unittest.main()
