"""Lightweight pre-release check: catch README/docs drift vs install.py, bin/, and internal links."""

from __future__ import annotations

import ast
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
DOC_FILES = (
    "README.md",
    "AGENTS.md",
    "docs/conductor-mode.md",
    "docs/foundry.md",
    "docs/taskboard.md",
    "docs/agent-usage-guide.md",
)
LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
STALE_DEFAULT_RE = re.compile(r"OFF by default\*?\*? for both fresh installs and upgrades", re.IGNORECASE)


def _install_skills(root: pathlib.Path = ROOT) -> tuple[str, ...]:
    tree = ast.parse((root / "install.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "SKILLS":
                    return tuple(ast.literal_eval(node.value))
    raise AssertionError("SKILLS tuple not found in install.py")


def _bin_wrappers(root: pathlib.Path = ROOT) -> list[str]:
    return sorted(
        p.name for p in (root / "bin").iterdir() if p.is_file() and p.name.startswith("roomdeck-")
    )


def check_docs_drift(root: pathlib.Path = ROOT) -> list[str]:
    errors: list[str] = []
    readme = (root / "README.md").read_text(encoding="utf-8")
    agents = (root / "AGENTS.md").read_text(encoding="utf-8")
    conductor = (root / "docs/conductor-mode.md").read_text(encoding="utf-8")

    # 1. Every bundled skill in install.py must be mentioned in AGENTS.md and docs/conductor-mode.md.
    for skill in _install_skills(root):
        if skill not in conductor:
            errors.append(f"docs/conductor-mode.md missing bundled skill: {skill}")
        short = skill.removeprefix("roomdeck-")
        if skill not in agents and f"{{{short}" not in agents and f",{short}" not in agents:
            errors.append(f"AGENTS.md missing bundled skill: {skill}")

    # 2. Every roomdeck-* CLI wrapper in bin/ must be documented in docs/conductor-mode.md.
    for wrapper in _bin_wrappers(root):
        if wrapper not in conductor:
            errors.append(f"docs/conductor-mode.md missing CLI wrapper: {wrapper}")

    # 3. Launcher stack flags must be documented in README.md and docs/conductor-mode.md.
    for flag in ("--full", "--simple", "--conductor"):
        if flag not in readme:
            errors.append(f"README.md missing launcher flag: {flag}")
        if flag not in conductor:
            errors.append(f"docs/conductor-mode.md missing launcher flag: {flag}")

    # 4. Catch stale v0.4/v0.5 default wording contradicted by v0.6.0 fresh-install full stack.
    for rel in ("README.md", "docs/foundry.md", "docs/taskboard.md"):
        text = (root / rel).read_text(encoding="utf-8")
        if STALE_DEFAULT_RE.search(text):
            errors.append(f"{rel} has stale 'OFF by default for both fresh installs and upgrades' wording")

    # 5. Internal relative markdown links must resolve to existing files in the repo.
    for rel in DOC_FILES:
        doc_path = root / rel
        if not doc_path.is_file():
            errors.append(f"missing doc file: {rel}")
            continue
        text = doc_path.read_text(encoding="utf-8")
        for match in LINK_RE.finditer(text):
            raw = match.group(1).strip()
            if not raw or raw.startswith(("#", "http://", "https://", "mailto:")):
                continue
            target_rel = raw.split("#", 1)[0]
            if not target_rel:
                continue
            target = (doc_path.parent / target_rel).resolve()
            if not target.exists():
                errors.append(f"{rel}: broken internal link '{raw}'")

    return errors


class DocsDriftTests(unittest.TestCase):
    def test_docs_match_code(self):
        self.assertEqual(check_docs_drift(ROOT), [])


if __name__ == "__main__":
    unittest.main()
