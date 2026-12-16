"""Regression tests for .chat-thinking-indicator CSS animation and ChatView lifecycle."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOMDECK_DIR = Path(__file__).resolve().parents[1]
STATIC_DIR = ROOMDECK_DIR / "roomdeck" / "static"
ROOM_UI_JS = STATIC_DIR / "room-ui.js"
SHARED_CSS = STATIC_DIR / "room-shared.css"
DECK_CSS = STATIC_DIR / "deck.css"
CHAT_JS = STATIC_DIR / "chat.js"


NODE_HARNESS = r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');

class FakeClassList {
  constructor(el) { this.el = el; }
  _set() { return new Set(this.el.className.split(/\s+/).filter(Boolean)); }
  _save(set) { this.el.className = [...set].join(' '); }
  add(...cls) { const s = this._set(); cls.forEach(c => s.add(c)); this._save(s); }
  remove(...cls) { const s = this._set(); cls.forEach(c => s.delete(c)); this._save(s); }
  contains(c) { return this._set().has(c); }
}

class FakeEl {
  constructor(tag) {
    this.tagName = tag.toUpperCase();
    this.className = '';
    this.classList = new FakeClassList(this);
    this.children = [];
    this.parentElement = null;
    this.dataset = {};
    this.style = {};
    this._text = '';
    this._attrs = {};
    this.hidden = false;
    this.disabled = false;
    this.value = '';
    this.scrollTop = 0;
    this.scrollHeight = 100;
    this.clientHeight = 100;
  }
  set textContent(v) {
    this._text = String(v ?? '');
    if (v === '') this.children = [];
  }
  get textContent() {
    if (this.children.length === 0) return this._text;
    return this._text + this.children.map(c => c.textContent).join('');
  }
  append(...nodes) {
    for (const n of nodes) {
      if (n == null) continue;
      if (typeof n === 'string') {
        const t = new FakeEl('#text');
        t._text = n;
        t.parentElement = this;
        this.children.push(t);
      } else {
        n.parentElement = this;
        this.children.push(n);
      }
    }
  }
  replaceChildren(...nodes) {
    this.children = [];
    this._text = '';
    this.append(...nodes);
  }
  remove() {
    if (!this.parentElement) return;
    this.parentElement.children = this.parentElement.children.filter(c => c !== this);
    this.parentElement = null;
  }
  setAttribute(k, v) { this._attrs[k] = String(v); }
  getAttribute(k) { return this._attrs[k] ?? null; }
  addEventListener() {}
  focus() {}
  closest(sel) {
    const cls = sel.startsWith('.') ? sel.slice(1) : sel;
    let cur = this;
    while (cur) {
      if (cur.classList?.contains(cls)) return cur;
      cur = cur.parentElement;
    }
    return null;
  }
  querySelectorAll(sel) {
    if (sel.startsWith(':scope > ')) {
      const rest = sel.slice(':scope > '.length).trim();
      const cls = rest.includes('.') ? rest.slice(rest.lastIndexOf('.') + 1).split(/[\s.]+/)[0] : null;
      return this.children.filter(ch => (cls ? ch.classList.contains(cls) : true));
    }
    const out = [];
    const tail = sel.split(/\s+/).pop() || '';
    const cls = tail.startsWith('.') ? tail.slice(1) : null;
    const walk = (node) => {
      for (const ch of node.children) {
        if (cls && ch.classList.contains(cls)) out.push(ch);
        walk(ch);
      }
    };
    walk(this);
    return out;
  }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
}

const document = {
  createElement: (tag) => new FakeEl(tag),
  createElementNS: (_ns, tag) => new FakeEl(tag),
  createTextNode: (t) => { const n = new FakeEl('#text'); n._text = String(t); return n; },
  addEventListener: () => {},
};

const ctx = {
  document,
  navigator: { clipboard: { writeText: async () => {} } },
  window: { addEventListener: () => {} },
  requestAnimationFrame: (fn) => fn(),
  cancelAnimationFrame: () => {},
  setTimeout,
  clearTimeout,
  URL,
  Intl,
  Date,
  Math,
  Number,
  String,
  Array,
  Object,
  Set,
  Map,
  RegExp,
  JSON,
  Promise,
};
ctx.globalThis = ctx;

vm.runInNewContext(fs.readFileSync(process.argv[1], 'utf8'), ctx);
vm.runInNewContext(fs.readFileSync(process.argv[2], 'utf8') + '\nthis.__ChatView = ChatView;', ctx);

async function run() {
  const view = {
    room: 'room-7',
    cli: 'agy',
    model: 'gemini-4-hydrogen-medium',
    openTurn: false,
    roomState: '',
    needsTerminal: false,
    _awaitingTurnStart: false,
    pendingAction: null,
    answeredActionIds: new Set(),
    _respondingActionId: null,
    _lastActionRespondedAt: 0,
    _actionCooldownTimer: null,
    _thinkingNode: null,
    _provisionalAskNode: null,
    pendingFollowups: [],
    _followupSeq: 0,
    _flushingFollowups: false,
    turn: null,
    toolGroup: null,
    tools: new Map(),
    count: 0,
    unbound: false,
    _userScrolledUp: false,
    _lastScrollTop: 0,
    _suppressScrollDetect: false,
    log: new FakeEl('div'),
    actionDock: new FakeEl('div'),
    banner: new FakeEl('div'),
    input: new FakeEl('textarea'),
    sendBtn: new FakeEl('button'),
    planBtn: new FakeEl('button'),
    planMode: false,
    composerNote: new FakeEl('div'),
    slashMenu: new FakeEl('div'),
    composerPopup: new FakeEl('div'),
    pane: {
      updateLatestBtn: () => {},
      hasForeignFocus: () => false,
      submitChat: async () => true,
    },
    autosize: () => {},
    hideSlashMenu: () => {},
    hideComposerPopup: () => {},
  };
  Object.setPrototypeOf(view, ctx.__ChatView.prototype);

  // 1. Stays at bottom across thinking/tool/result events while openTurn is true
  view.openTurn = true;
  view.add([{ kind: 'thinking', text: 'analyzing' }]);
  let indicators = view.log.querySelectorAll('.chat-thinking-indicator');
  assert.equal(indicators.length, 1, 'indicator must render during openTurn');
  assert.equal(view.log.children[view.log.children.length - 1], indicators[0], 'indicator must be at log bottom');
  assert.equal(indicators[0].querySelectorAll('.chat-thinking-dot').length, 3, 'indicator must render 3 dots');

  view.add([{ kind: 'tool', id: 't1', name: 'Read', text: 'a.py' }]);
  indicators = view.log.querySelectorAll('.chat-thinking-indicator');
  assert.equal(indicators.length, 1, 'indicator must not duplicate');
  assert.equal(view.log.children[view.log.children.length - 1], indicators[0], 'indicator must stay at bottom after tool event');

  view.add([{ kind: 'result', id: 't1', text: 'ok' }]);
  indicators = view.log.querySelectorAll('.chat-thinking-indicator');
  assert.equal(indicators.length, 1);
  assert.equal(view.log.children[view.log.children.length - 1], indicators[0], 'indicator must stay at bottom after result event');

  // 2. Clears immediately when turn ends
  view.openTurn = false;
  view.syncThinkingIndicator();
  assert.equal(view.log.querySelector('.chat-thinking-indicator'), null, 'indicator must clear when turn ends');

  // 3. Shows when roomState === 'working' (e.g. switching to active room) and clears on 'idle'
  view.setRoomState('working');
  assert.ok(view.log.querySelector('.chat-thinking-indicator'), 'indicator must render when roomState is working');
  view.setRoomState('idle');
  assert.equal(view.log.querySelector('.chat-thinking-indicator'), null, 'indicator must clear immediately on idle');

  // 4. Clears immediately when question/approval card appears and stays hidden while pending
  view.setRoomState('working');
  assert.ok(view.log.querySelector('.chat-thinking-indicator'));
  view.setPendingAction({
    id: 'act-1',
    kind: 'question',
    mode: 'choices',
    questions: [{ question: 'Proceed?', options: [{ label: 'Yes' }] }],
  });
  assert.equal(view.log.querySelector('.chat-thinking-indicator'), null, 'indicator must clear when pendingAction is shown');
  view.setRoomState('working');
  assert.equal(view.log.querySelector('.chat-thinking-indicator'), null, 'indicator must stay hidden while pendingAction is active');

  view.setPendingAction(null);
  view.setNeedsTerminal(true);
  assert.equal(view.log.querySelector('.chat-thinking-indicator'), null, 'indicator must stay hidden when needsTerminal is true');
  view.setNeedsTerminal(false);
  view.setRoomState('idle');

  // 5. Never force-scrolls when user has scrolled up (!atEnd())
  view.log.scrollHeight = 1000;
  view.log.clientHeight = 100;
  view.log.scrollTop = 120;
  view._userScrolledUp = true;
  view.openTurn = true;
  view.add([{ kind: 'thinking', text: 'more work' }]);
  assert.equal(view.log.scrollTop, 120, 'must not force-scroll when user scrolled up');
  assert.ok(view.log.querySelector('.chat-thinking-indicator'), 'indicator still appends at bottom');
}

run().catch(err => { console.error(err); process.exit(1); });
"""


def test_thinking_indicator_css_and_no_badge_animation():
    shared_css = SHARED_CSS.read_text(encoding="utf-8")
    deck_css = DECK_CSS.read_text(encoding="utf-8")

    assert ".chat-thinking-indicator" in shared_css
    assert ".chat-thinking-icon" in shared_css
    assert ".chat-thinking-dot" in shared_css
    assert "@keyframes chat-thinking-float" in shared_css
    assert "@keyframes chat-thinking-wave" in shared_css
    assert "@keyframes chat-thinking-icon-pulse" in shared_css
    assert "@keyframes chat-thinking-dot-pulse" in shared_css
    assert "var(--muted)" in shared_css

    for kf_name in ("chat-thinking-icon-pulse", "chat-thinking-dot-pulse"):
        kf_match = re.search(
            rf"@keyframes\s+{kf_name}\s*\{{(?P<body>(?:\s*[^{{}}]+\{{[^{{}}]*\}})+)\s*\}}",
            shared_css,
            flags=re.S,
        )
        assert kf_match, f"@keyframes {kf_name} block must exist"
        assert "transform" not in kf_match.group("body"), (
            f"@keyframes {kf_name} must pulse opacity only without transform"
        )

    reduced_match = re.search(
        r"@media\s*\(\s*prefers-reduced-motion:\s*reduce\s*\)\s*\{(?P<body>(?:\s*[^{}]+\{[^{}]*\})+)\s*\}",
        shared_css,
        flags=re.S,
    )
    assert reduced_match, "prefers-reduced-motion block must exist"
    reduced_body = reduced_match.group("body")
    assert re.search(r"\.chat-thinking-dot\s*\{[^}]*transform:\s*none", reduced_body, flags=re.S), (
        "prefers-reduced-motion fallback must disable dot motion"
    )
    assert re.search(
        r"\.chat-thinking-dot\s*\{[^}]*animation:\s*chat-thinking-dot-pulse\b",
        reduced_body,
        flags=re.S,
    ), "prefers-reduced-motion fallback must keep motionless opacity pulse on dots"
    assert re.search(r"\.chat-thinking-icon\s*\{[^}]*transform:\s*none", reduced_body, flags=re.S), (
        "prefers-reduced-motion fallback must disable icon motion"
    )
    assert re.search(
        r"\.chat-thinking-icon\s*\{[^}]*animation:\s*chat-thinking-icon-pulse\b",
        reduced_body,
        flags=re.S,
    ), "prefers-reduced-motion fallback must keep motionless opacity pulse on icon"

    for line in deck_css.splitlines():
        if ".state-badge" in line or ".state-dot" in line:
            assert "animation" not in line, f"header badge/sidebar dot must remain static: {line}"


def test_thinking_indicator_lifecycle():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    res = subprocess.run(
        [node, "-e", NODE_HARNESS, str(ROOM_UI_JS), str(CHAT_JS)],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert res.returncode == 0, f"stdout:\n{res.stdout}\nstderr:\n{res.stderr}"
