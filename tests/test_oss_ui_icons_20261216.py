"""Regression tests for 2026-12-16 OSS UI icon-first and text-reduction cleanups."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_DIR = Path(__file__).resolve().parents[1]
STATIC_DIR = REPO_DIR / "roomdeck" / "static"


def test_closed_lightbox_dialog_hidden():
    shared_css = (STATIC_DIR / "room-shared.css").read_text(encoding="utf-8")
    assert "dialog.chat-lb:not([open]) { display: none; }" in shared_css


def test_orphaned_usage_toggle_and_redundant_captions_removed():
    index_html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    deck_css = (STATIC_DIR / "deck.css").read_text(encoding="utf-8")
    deck_js = (STATIC_DIR / "deck.js").read_text(encoding="utf-8")
    chat_js = (STATIC_DIR / "chat.js").read_text(encoding="utf-8")
    shared_css = (STATIC_DIR / "room-shared.css").read_text(encoding="utf-8")

    assert 'id="usage-toggle"' not in index_html
    assert "sec-collapsible" not in index_html
    assert "sec-collapsible" not in deck_css
    assert "usageToggle" not in deck_js
    assert "常設ルーム" not in deck_js
    assert "ローカル作業ルーム" not in deck_js
    assert "作業 0 件" not in chat_js
    assert "作業 ${n} 件" not in chat_js
    assert ".chat-thinking-wave" not in shared_css
    assert ".chat-thinking-label" not in shared_css


def test_gpt_display_labels_and_status_icons_present():
    room_ui_js = (STATIC_DIR / "room-ui.js").read_text(encoding="utf-8")
    deck_js = (STATIC_DIR / "deck.js").read_text(encoding="utf-8")
    deck_css = (STATIC_DIR / "deck.css").read_text(encoding="utf-8")

    assert "codex: 'GPT'" in room_ui_js
    assert "codex: { label: 'GPT'" in room_ui_js
    assert "codex: 'GPT'" in deck_js
    assert "const STATUS_ICONS = {" in deck_js
    assert "function setStatusIcon(" in deck_js
    assert ".status-icon[data-status=\"working\"] svg" in deck_css
    assert "@keyframes status-spin" in deck_css
    assert re.search(
        r"@media\s*\(\s*prefers-reduced-motion:\s*reduce\s*\)\s*\{[^}]*\.status-icon\[data-status=\"working\"\]\s*svg\s*\{[^}]*animation:\s*none",
        deck_css,
        flags=re.S,
    )
    assert ".tab .state-dot, .tab .fs-val { display: none; }" not in deck_css
    assert ".pane.menu-pane .tab .close-btn, .pane.menu-pane .tab .state-dot { display: none; }" in deck_css
    assert "p.stateBadge.textContent = '';" in deck_js
    assert "p.stateBadge.hidden = true;" in deck_js


def test_thinking_indicator_is_icon_only_with_tooltip():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    script = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

class El {
  constructor(tag) {
    this.tagName = tag.toUpperCase();
    this.className = '';
    this.children = [];
    this.dataset = {};
    this._attrs = {};
    this.title = '';
  }
  append(...nodes) { this.children.push(...nodes); }
  setAttribute(k, v) { this._attrs[k] = String(v); }
  getAttribute(k) { return this._attrs[k] ?? null; }
}
const ctx = {
  document: {
    createElement: (t) => new El(t),
    createElementNS: (_ns, t) => new El(t),
  },
};
vm.runInNewContext(fs.readFileSync(process.argv[1], 'utf8'), ctx);
const el = ctx.createThinkingIndicator({ text: 'Thinking' });
assert.equal(el.dataset.status, 'thinking');
assert.equal(el.title, 'Thinking');
assert.equal(el.getAttribute('aria-label'), 'Thinking');
assert.equal(el.children.length, 2);
assert.ok((el.children[0].getAttribute('class') || el.children[0].className).includes('chat-thinking-icon'));
assert.equal(el.children[1].className, 'chat-thinking-dots');
"""
    res = subprocess.run(
        [node, "-e", script, str(STATIC_DIR / "room-ui.js")],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert res.returncode == 0, f"stdout:\n{res.stdout}\nstderr:\n{res.stderr}"
