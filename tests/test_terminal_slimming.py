"""Tests for RoomDeck terminal slimming (A-1..A-3, B-1..B-6)."""

import json
import pathlib
import subprocess
import unittest

STATIC_DIR = pathlib.Path(__file__).resolve().parents[1] / "roomdeck" / "static"


def _run_node(script: str) -> str:
    proc = subprocess.run(
        ["node", "-e", script],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if proc.returncode != 0:
        raise AssertionError(f"Node failed ({proc.returncode}):\n{proc.stderr}\n{proc.stdout}")
    return proc.stdout


class TerminalSlimmingTests(unittest.TestCase):
    def test_a1_a2_a3_chat_mode_skips_stream_frame_and_resize(self):
        script = f"""
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');

function makeClassList(el) {{
  const s = new Set();
  return {{
    add: (...a) => a.forEach(x => s.add(x)),
    remove: (...a) => a.forEach(x => s.delete(x)),
    toggle: (x, f) => {{ const v = f === undefined ? !s.has(x) : !!f; if (v) s.add(x); else s.delete(x); return v; }},
    contains: x => s.has(x),
  }};
}}
function makeEl(tag, cls = '') {{
  const el = {{
    tagName: String(tag).toUpperCase(),
    className: cls,
    children: [],
    style: {{ setProperty() {{}}, removeProperty() {{}} }},
    dataset: {{}},
    hidden: false,
    scrollTop: 0,
    scrollHeight: 100,
    clientWidth: 800,
    clientHeight: 400,
    textContent: '',
    value: '',
    setAttribute() {{}},
    getAttribute() {{ return null; }},
    addEventListener() {{}},
    removeEventListener() {{}},
    closest() {{ return null; }},
    querySelectorAll() {{ return []; }},
    querySelector() {{ return null; }},
    getBoundingClientRect() {{ return {{ width: 80, height: 16, left: 0, top: 0, right: 80, bottom: 16 }}; }},
    append(...kids) {{ for (const k of kids) if (k && typeof k === 'object') {{ k.parentElement = el; k.parentNode = el; el.children.push(k); }} }},
    replaceChildren(...kids) {{ el.children = []; el.append(...kids); }},
    appendChild(k) {{ if (k && typeof k === 'object') {{ k.parentElement = el; k.parentNode = el; el.children.push(k); }} return k; }},
    remove() {{}},
    normalize() {{}},
    focus() {{}},
    contains() {{ return false; }},
    get firstChild() {{ return el.children[0] || null; }},
    get lastChild() {{ return el.children[el.children.length - 1] || null; }},
    get childElementCount() {{ return el.children.length; }},
  }};
  el.classList = makeClassList(el);
  return el;
}}

const eventSources = [];
const fetchCalls = [];
class FakeEventSource {{
  constructor(url) {{ this.url = url; this.listeners = {{}}; eventSources.push(this); }}
  addEventListener(ev, fn) {{ this.listeners[ev] = fn; }}
  close() {{ this.closed = true; }}
}}

const storeData = {{}};
const ctx = vm.createContext({{
  console,
  setTimeout,
  clearTimeout,
  setInterval: () => 0,
  clearInterval: () => {{}},
  Date,
  Math,
  JSON,
  Set,
  Map,
  URLSearchParams,
  EventSource: FakeEventSource,
  ResizeObserver: class {{ observe() {{}} disconnect() {{}} }},
  NodeFilter: {{ SHOW_TEXT: 4 }},
  devicePixelRatio: 1,
  location: {{ search: '', pathname: '/', href: 'http://127.0.0.1:7690/' }},
  navigator: {{}},
  localStorage: {{ getItem: k => storeData[k] ?? null, setItem: (k, v) => {{ storeData[k] = String(v); }}, removeItem: k => {{ delete storeData[k]; }} }},
  getComputedStyle: () => ({{ getPropertyValue: () => 'monospace' }}),
  getSelection: () => ({{ isCollapsed: true, rangeCount: 0 }}),
  matchMedia: () => ({{ matches: false, addEventListener() {{}} }}),
  crypto: {{ randomUUID: () => 'test-uuid' }},
  addEventListener() {{}},
  fetch: async (url, opts) => {{
    fetchCalls.push({{ url, opts }});
    return {{ ok: true, status: 200, json: async () => ({{ ok: true, lines: [] }}) }};
  }},
  document: {{
    hidden: false,
    documentElement: makeEl('html'),
    body: makeEl('body'),
    createElement: tag => makeEl(tag),
    createElementNS: (ns, tag) => makeEl(tag),
    createTextNode: data => ({{ nodeType: 3, data }}),
    createTreeWalker: () => ({{ nextNode: () => false }}),
    getElementById: () => makeEl('div'),
    querySelectorAll: () => [],
    querySelector: () => null,
    addEventListener() {{}},
  }},
  window: {{}},
}});
ctx.window = ctx;
ctx.window.addEventListener = () => {{}};

for (const name of ['themes.js', 'display.js', 'room-ui.js', 'chat.js', 'deck.js']) {{
  const src = fs.readFileSync({json.dumps(str(STATIC_DIR))} + '/' + name, 'utf8');
  vm.runInContext(src, ctx, {{ filename: name }});
}}

const api = vm.runInContext('({{ deck, Pane, ChatMode }})', ctx);
const p1 = new api.Pane(api.deck);
p1.room = 'room-1';
p1.sessionRef = '1:$1:1';
p1.chat = {{
  node: makeEl('div', 'chat'),
  open() {{}},
  close() {{}},
  scrollToEnd() {{}},
  atEnd() {{ return true; }},
  unbound: false,
}};
p1.chatAvailable = () => true;
api.ChatMode.setPref('room-1', 'chat');
p1.applyView();

const p2 = new api.Pane(api.deck);
p2.room = 'room-2';
p2.sessionRef = '1:$2:1';
p2.chat = {{
  node: makeEl('div', 'chat'),
  open() {{}},
  close() {{}},
  scrollToEnd() {{}},
  atEnd() {{ return true; }},
  unbound: false,
}};
p2.chatAvailable = () => true;
api.ChatMode.setPref('room-2', 'term');
p2.applyView();

api.deck.panes = [p1, p2];
api.deck.connect();

// A-1: only term-mode room-2 is subscribed, chat-mode room-1 is excluded
assert.strictEqual(eventSources.length, 1);
assert.ok(eventSources[0].url.includes('rooms=room-2'), 'Expected only room-2 in stream URL, got ' + eventSources[0].url);
assert.ok(!eventSources[0].url.includes('room-1'), 'Chat-mode room-1 must not be in stream URL');

// A-2: frame() on chat-mode pane must be a no-op
let renderCalled = 0;
p1.render = () => {{ renderCalled += 1; }};
p1.frame({{ full: true, lines: {{ 0: 'hello' }}, total: 1, alt: false, wheel: false, cols: 80, cwd: '/tmp', cursor: [0, 0], showCursor: true }});
assert.strictEqual(renderCalled, 0, 'frame() must skip render() when showingChat()');

// A-3: fit() and refit() on chat-mode pane must not schedule resize
p1.size = '';
p1.fit();
assert.strictEqual(p1.fitTimer, null, 'fit() must not schedule resize in chat mode');
p1.refit();
assert.strictEqual(p1.fitTimer, null, 'refit() must not schedule resize in chat mode');

// Switching all panes to chat disconnects EventSource
api.ChatMode.setPref('room-2', 'chat');
p2.applyView();
api.deck.connect();
assert.strictEqual(api.deck.source, null, 'EventSource must disconnect when all panes show chat');
"""
        _run_node(script)

    def test_b2_b3_b4_b5_b6_removed_features(self):
        deck_js = (STATIC_DIR / "deck.js").read_text(encoding="utf-8")
        display_js = (STATIC_DIR / "display.js").read_text(encoding="utf-8")

        for removed in ("applyNoiseFolds", "findDockStart", "syncHistory", "touchPullPx", "redrawBtn"):
            self.assertNotIn(removed, deck_js, f"{removed} should be removed from deck.js")

        for removed in ("urlContinuation", "joinSelectedLines", "linkifyContainer"):
            self.assertNotIn(removed, display_js, f"{removed} should be removed from display.js")


if __name__ == "__main__":
    unittest.main()
