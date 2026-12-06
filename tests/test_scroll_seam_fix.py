import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from roomdeck import room, server  # noqa: E402

STATIC = Path(__file__).resolve().parents[1] / "roomdeck" / "static"


def run_node(script):
    proc = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise AssertionError(f"node exited {proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")


class ServerScrollSeamAndResizeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patched = mock.patch.dict(os.environ, {"ROOMDECK_TMUX_SOCKET": str(Path(self.tmp.name) / "tmux.sock")})
        self.patched.start()
        os.environ.pop("TMUX", None)
        room.tmux(
            "new-session", "-d", "-s", "room-1", "-x", "80", "-y", "10",
            "sh -c 'trap \"echo WINCH_HIT\" WINCH; while :; do sleep 0.05; done'",
        )
        server.viewers.clear()

    def tearDown(self):
        room.tmux("kill-session", "-t", "=room-1")
        self.patched.stop()
        self.tmp.cleanup()

    def test_snapshot_and_history_include_hist_size(self):
        room.tmux("new-session", "-d", "-s", "room-2", "-x", "80", "-y", "10", "bash --norc --noprofile")
        try:
            time.sleep(0.25)
            snap0 = server.snapshot("room-2")
            self.assertIn("histSize", snap0)
            self.assertEqual(snap0["histSize"], 0)

            server.send_text("room-2", "seq -f 'SEAM_%02g' 1 25")
            server.send_keys("room-2", ["Enter"])
            time.sleep(0.4)
            snap1 = server.snapshot("room-2")
            self.assertGreater(snap1["histSize"], 0)

            httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{httpd.server_port}/api/history?room=room-2&lines=50") as res:
                    data = json.loads(res.read().decode("utf-8"))
                self.assertEqual(data["histSize"], snap1["histSize"])
                self.assertTrue(any("SEAM_01" in ln for ln in data["lines"]))
            finally:
                httpd.shutdown()
                httpd.server_close()
        finally:
            room.tmux("kill-session", "-t", "=room-2")

    def test_resize_skips_unchanged_dimensions_without_sigwinch(self):
        server.watch_start("room-1")
        server.resize("room-1", 70, 15)
        time.sleep(0.15)
        before = room.tmux("capture-pane", "-p", "-t", "=room-1:").stdout.count("WINCH_HIT")
        server.resize("room-1", 70, 15)
        time.sleep(0.15)
        after = room.tmux("capture-pane", "-p", "-t", "=room-1:").stdout.count("WINCH_HIT")
        self.assertEqual(after, before)
        server.watch_end("room-1")

    def test_redraw_bumps_and_restores_dimensions(self):
        server.watch_start("room-1")
        server.resize("room-1", 70, 15)
        time.sleep(0.15)
        before = room.tmux("capture-pane", "-p", "-t", "=room-1:").stdout.count("WINCH_HIT")
        server.redraw("room-1", 70, 15)
        time.sleep(0.15)
        after = room.tmux("capture-pane", "-p", "-t", "=room-1:").stdout.count("WINCH_HIT")
        self.assertGreater(after, before)
        dims = room.tmux("display-message", "-p", "-t", "=room-1:", "#{window_width}x#{window_height}").stdout.strip()
        self.assertEqual(dims, "70x15")
        server.watch_end("room-1")

    def test_history_with_size_is_atomic_under_rapid_stream(self):
        room.tmux("new-session", "-d", "-s", "room-3", "-x", "80", "-y", "10", "bash --norc --noprofile")
        try:
            time.sleep(0.25)
            server.send_text("room-3", "for i in $(seq -w 1 400); do echo ROW_$i; sleep 0.002; done")
            server.send_keys("room-3", ["Enter"])
            collected = []
            hist_at = 0
            deadline = time.monotonic() + 8.0
            while time.monotonic() < deadline:
                lines, srv_size = server.history_with_size("room-3", 200)
                if srv_size > hist_at:
                    delta = srv_size - hist_at
                    self.assertLessEqual(delta, len(lines))
                    collected.extend(lines[-delta:])
                    hist_at = srv_size
                rows = [int(ln.strip().split("_")[1]) for ln in collected if ln.strip().startswith("ROW_")]
                if rows and rows[-1] >= 380:
                    break
                time.sleep(0.012)
            rows = [int(ln.strip().split("_")[1]) for ln in collected if ln.strip().startswith("ROW_")]
            self.assertGreater(len(rows), 300)
            expected = list(range(rows[0], rows[0] + len(rows)))
            self.assertEqual(rows, expected, "history_with_size had gaps or duplicates during rapid stream")
        finally:
            room.tmux("kill-session", "-t", "=room-3")

    def test_scrollbar_gutter_stable_css_present(self):
        css = (STATIC / "deck.css").read_text(encoding="utf-8")
        self.assertIn("scrollbar-gutter: stable", css)


class DeckScrollSeamClientTest(unittest.TestCase):
    def _node_harness(self, body_js):
        themes_js = str(STATIC / "themes.js")
        deck_js = str(STATIC / "deck.js")
        return f"""
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

function makeNode(tag = 'div', cls = '') {{
  const classes = new Set(cls ? cls.split(/\\s+/).filter(Boolean) : []);
  const node = {{
    tagName: tag.toUpperCase(),
    className: cls,
    children: [],
    style: {{ setProperty() {{}}, removeProperty() {{}} }},
    dataset: {{}},
    _text: '',
    hidden: false,
    classList: {{
      add: (...xs) => xs.forEach(x => classes.add(x)),
      remove: (...xs) => xs.forEach(x => classes.delete(x)),
      toggle: (x, force) => {{
        if (force === undefined) {{
          if (classes.has(x)) {{ classes.delete(x); return false; }}
          classes.add(x); return true;
        }}
        if (force) classes.add(x); else classes.delete(x);
        return Boolean(force);
      }},
      contains: x => classes.has(x),
    }},
    setAttribute() {{}},
    append(...items) {{ for (const it of items) this.appendChild(it); }},
    appendChild(item) {{
      if (typeof item === 'string') item = {{ nodeType: 3, data: item, textContent: item }};
      item.parentNode = this;
      this.children.push(item);
      return item;
    }},
    replaceChildren(...items) {{
      this.children = [];
      this.append(...items);
    }},
    remove() {{
      if (this.parentNode && Array.isArray(this.parentNode.children)) {{
        const idx = this.parentNode.children.indexOf(this);
        if (idx >= 0) this.parentNode.children.splice(idx, 1);
      }}
    }},
    _listeners: {{}},
    addEventListener(type, fn) {{
      if (!this._listeners[type]) this._listeners[type] = [];
      this._listeners[type].push(fn);
    }},
    dispatchEvent(ev) {{
      for (const fn of (this._listeners[ev.type] || [])) fn(ev);
    }},
    getBoundingClientRect() {{ return {{ width: 100, height: 20, top: 0, left: 0, right: 100 }}; }},
    querySelectorAll() {{ return []; }},
    querySelector() {{ return null; }},
    closest() {{ return null; }},
    focus() {{}},
    get textContent() {{
      if (this.children.length) return this.children.map(c => c.textContent ?? c.data ?? '').join('');
      return this._text;
    }},
    set textContent(v) {{
      this._text = String(v);
      if (v === '') this.children = [];
    }},
    get childElementCount() {{ return this.children.length; }},
    get lastChild() {{ return this.children[this.children.length - 1] || null; }},
    clientWidth: 800,
    clientHeight: 200,
    _scrollTop: 0,
    get scrollHeight() {{
      if (this.className === 'screen') {{
        const histN = this.children[0]?.children?.length || 0;
        const liveN = this.children[1]?.children?.length || 0;
        return Math.max(this.clientHeight, (histN + liveN) * 20);
      }}
      return 200;
    }},
    get scrollTop() {{ return this._scrollTop; }},
    set scrollTop(v) {{
      const maxTop = Math.max(0, this.scrollHeight - this.clientHeight);
      this._scrollTop = Math.max(0, Math.min(v, maxTop));
    }},
    scrollBy(dx, dy) {{ this.scrollTop = this._scrollTop + dy; }},
  }};
  return node;
}}

const resizePosts = [];
let resolveResize = null;
let serverHistory = [];
let serverHistSize = 0;
let onHistoryFetch = null;

class FakeEventSource {{
  constructor(url) {{ this.url = url; this.listeners = {{}}; }}
  addEventListener(k, fn) {{ this.listeners[k] = fn; }}
  close() {{}}
}}

const ctx = vm.createContext({{
  console, setTimeout, clearTimeout, setInterval: () => 0, clearInterval: () => {{}}, URL, URLSearchParams,
  devicePixelRatio: 1,
  NodeFilter: {{ SHOW_TEXT: 4 }},
  matchMedia: () => ({{ matches: false, addEventListener() {{}} }}),
  localStorage: {{ getItem() {{ return null; }}, setItem() {{}} }},
  sessionStorage: {{ getItem() {{ return 'win1'; }}, setItem() {{}} }},
  location: {{ search: '', origin: 'http://127.0.0.1' }},
  ResizeObserver: class {{ observe() {{}} }},
  EventSource: FakeEventSource,
  fetch: async (url, opts) => {{
    if (url === 'api/resize') {{
      const body = JSON.parse(opts.body);
      resizePosts.push(body);
      if (resolveResize) await new Promise(r => {{ resolveResize = r; }});
      return {{ ok: true, status: 200, json: async () => ({{ ok: true }}) }};
    }}
    if (String(url).startsWith('api/history')) {{
      const u = new URL(url, 'http://127.0.0.1');
      const count = Number(u.searchParams.get('lines') || '500');
      if (onHistoryFetch) await onHistoryFetch(count);
      return {{
        ok: true,
        status: 200,
        json: async () => ({{ lines: serverHistory.slice(-count), histSize: serverHistSize }}),
      }};
    }}
    return {{ ok: true, status: 200, json: async () => ({{ rooms: [] }}) }};
  }},
  document: {{
    hidden: false,
    documentElement: makeNode('html'),
    createElement: (tag) => makeNode(tag),
    createTextNode: (data) => ({{ nodeType: 3, data, textContent: data }}),
    createTreeWalker: () => ({{ nextNode: () => false }}),
    createRange: () => ({{ setStart() {{}}, setEnd() {{}}, selectNodeContents() {{}}, getBoundingClientRect: () => ({{ left: 0, right: 0 }}) }}),
    getElementById: () => makeNode('div'),
    querySelectorAll: () => [],
    fonts: {{ ready: Promise.resolve() }},
    _listeners: {{}},
    addEventListener(type, fn) {{
      if (!this._listeners[type]) this._listeners[type] = [];
      this._listeners[type].push(fn);
    }},
    dispatchEvent(ev) {{
      for (const fn of (this._listeners[ev.type] || [])) fn(ev);
    }},
  }},
  window: null,
  addEventListener() {{}},
  getComputedStyle: () => ({{ getPropertyValue: () => 'monospace' }}),
}});
ctx.window = ctx;
ctx.window.addEventListener = () => {{}};

for (const file of [{themes_js!r}, {deck_js!r}]) {{
  vm.runInContext(fs.readFileSync(file, 'utf8'), ctx, {{ filename: file }});
}}

ctx.assert = assert;
ctx.resizePosts = resizePosts;
ctx.setServerHistory = (lines, histSize) => {{ serverHistory = lines; serverHistSize = histSize; }};
ctx.setOnHistoryFetch = fn => {{ onHistoryFetch = fn; }};
ctx.holdResize = () => {{ resolveResize = () => {{}}; }};
ctx.releaseResize = () => {{ if (resolveResize) {{ const fn = resolveResize; resolveResize = null; fn(); }} }};
await vm.runInContext("(async () => {{\\n" + {json.dumps(body_js)} + "\\n}})()", ctx);
"""

    def test_hist_live_seam_syncs_scrolled_off_lines_without_dropping(self):
        run_node(self._node_harness("""
const pane = new Pane(deck);
pane.room = 'main';
pane.cols = 80;
const dim = pane.paneSize();

const hist0 = ['H1', 'H2', 'H3', 'H4', 'H5'];
setServerHistory(hist0, 5);
const live0 = ['L1', 'L2', 'L3', 'L4', 'L5', 'L6', 'L7', 'L8', 'L9', 'L10'];
pane.frame({
  full: true,
  lines: Object.fromEntries(live0.map((v, i) => [i, v])),
  total: live0.length,
  alt: false,
  wheel: false,
  cols: dim.cols,
  rows: dim.rows,
  histSize: 5,
  cwd: '/',
  cursor: [0, 9],
  showCursor: true,
});

pane.screen.scrollTop = 0;
await pane.loadHistory();
assert.equal(pane.hist.children.length, 5);
pane.screen.scrollTop = 40;

const hist1 = ['H1', 'H2', 'H3', 'H4', 'H5', 'L1', 'L2', 'L3'];
setServerHistory(hist1, 8);
const live1 = ['L4', 'L5', 'L6', 'L7', 'L8', 'L9', 'L10', 'L11', 'L12', 'L13'];
pane.frame({
  full: true,
  lines: Object.fromEntries(live1.map((v, i) => [i, v])),
  total: live1.length,
  alt: false,
  wheel: false,
  cols: dim.cols,
  rows: dim.rows,
  histSize: 8,
  cwd: '/',
  cursor: [0, 9],
  showCursor: true,
});

await new Promise(r => setTimeout(r, 20));
const histTexts = [...pane.hist.children.map(n => n.textContent)];
const liveTexts = [...pane.live.children.map(n => n.textContent)];
assert.equal(JSON.stringify(histTexts), JSON.stringify(hist1), 'hist must include newly scrolled-off L1..L3');
assert.equal(JSON.stringify(liveTexts), JSON.stringify(live1));
assert.equal(pane.screen.scrollTop, 40, 'scrollTop must stay anchored, not jump to bottom');

pane.screen.scrollTop = pane.screen.scrollHeight;
const live2 = ['L5', 'L6', 'L7', 'L8', 'L9', 'L10', 'L11', 'L12', 'L13', 'L14'];
setServerHistory([...hist1, 'L4'], 9);
pane.frame({
  full: true,
  lines: Object.fromEntries(live2.map((v, i) => [i, v])),
  total: live2.length,
  alt: false,
  wheel: false,
  cols: dim.cols,
  rows: dim.rows,
  histSize: 9,
  cwd: '/',
  cursor: [0, 9],
  showCursor: true,
});
assert.equal(pane.hist.children.length, 0, 'hist must clear when atBottom with changed frame');
assert.equal(pane.histLines, 0);
"""))

    def test_midstream_frame_does_not_thrash_resize(self):
        run_node(self._node_harness("""
const pane = new Pane(deck);
pane.room = 'main';
const dim = pane.paneSize();

pane.frame({
  full: true,
  lines: { 0: 'boot' },
  total: 1,
  alt: false,
  wheel: false,
  cols: dim.cols,
  rows: dim.rows,
  histSize: 0,
  cwd: '/',
  cursor: [0, 0],
  showCursor: true,
});
pane.refit();
await new Promise(r => setTimeout(r, 150));
assert.equal(resizePosts.length, 0, 'refit() must not post api/resize when frame already matches paneSize');

pane.frame({
  full: false,
  lines: { 0: 'streaming bullet 3...' },
  total: 1,
  alt: false,
  wheel: false,
  cols: dim.cols - 4,
  rows: dim.rows,
  histSize: 0,
  cwd: '/',
  cursor: [0, 0],
  showCursor: true,
});
assert.ok(!pane.fitTimer, 'incremental streaming frame must not schedule immediate mid-stream resize');
clearTimeout(pane.reconcileTimer);
pane.reconcileTimer = null;

holdResize();
pane.size = '';
pane.fit();
await new Promise(r => setTimeout(r, 140));
assert.equal(pane.resizeInFlight, true);
assert.equal(pane.fitTimer, null);
pane.frame({
  full: true,
  lines: { 0: 'boot' },
  total: 1,
  alt: false,
  wheel: false,
  cols: dim.cols - 4,
  rows: dim.rows,
  histSize: 0,
  cwd: '/',
  cursor: [0, 0],
  showCursor: true,
});
assert.equal(pane.fitTimer, null, 'frame() must not schedule fitTimer while resizeInFlight is true');
releaseResize();
await new Promise(r => setTimeout(r, 20));
assert.equal(pane.resizeInFlight, false);
"""))

    def test_sync_history_handles_burst_over_32_and_trailing_lines_in_flight(self):
        run_node(self._node_harness("""
const pane = new Pane(deck);
pane.room = 'main';
pane.cols = 80;
const dim = pane.paneSize();

const hist0 = ['H1', 'H2', 'H3', 'H4', 'H5'];
const liveLines = Object.fromEntries(Array.from({ length: 12 }, (_, i) => [i, `L_${i}`]));
setServerHistory(hist0, 5);
pane.frame({
  full: true, lines: liveLines, total: 12, alt: false, wheel: false,
  cols: dim.cols, rows: dim.rows, histSize: 5, cwd: '/', cursor: [0, 0], showCursor: true,
});
pane.screen.scrollTop = 0;
await pane.loadHistory();
pane.screen.scrollTop = 20;

const burst = Array.from({ length: 50 }, (_, i) => `B_${i + 1}`);
let fetchCount = 0;
setOnHistoryFetch(async () => {
  fetchCount += 1;
  if (fetchCount === 1) {
    setServerHistory([...hist0, ...burst], 55);
  }
});

pane.frame({
  full: true, lines: liveLines, total: 12, alt: false, wheel: false,
  cols: dim.cols, rows: dim.rows, histSize: 10, cwd: '/', cursor: [0, 0], showCursor: true,
});
await new Promise(r => setTimeout(r, 40));
assert.equal(pane.hist.children.length, 55, 'must widen want and sync all 50 burst lines');

let iterCalls = 0;
let release4th = null;
setOnHistoryFetch(async () => {
  iterCalls += 1;
  if (iterCalls < 4) {
    const n = 56 + iterCalls;
    setServerHistory([...hist0, ...burst, ...Array.from({ length: iterCalls + 1 }, (_, i) => `T_${i}`)], n);
    pane.latestHistSize = n + 1;
  } else if (iterCalls === 4) {
    setServerHistory([...hist0, ...burst, 'T_0', 'T_1', 'T_2', 'T_3'], 59);
    await new Promise(r => { release4th = r; });
  }
});
setServerHistory([...hist0, ...burst, 'T_0'], 56);
pane.frame({
  full: false, lines: { 0: 'L_x' }, total: 12, alt: false, wheel: false,
  cols: dim.cols, rows: dim.rows, histSize: 56, cwd: '/', cursor: [0, 0], showCursor: true,
});
for (let t = 0; t < 100 && !release4th; t++) await new Promise(r => setTimeout(r, 10));
assert.ok(release4th, 'must reach 4th iteration');
const finalHist = [...hist0, ...burst, 'T_0', 'T_1', 'T_2', 'T_3', 'T_4'];
setServerHistory(finalHist, 60);
pane.frame({
  full: false, lines: { 0: 'L_y' }, total: 12, alt: false, wheel: false,
  cols: dim.cols, rows: dim.rows, histSize: 60, cwd: '/', cursor: [0, 0], showCursor: true,
});
setOnHistoryFetch(null);
release4th();
await new Promise(r => setTimeout(r, 40));
assert.equal(pane.hist.children.length, 60, 'must re-trigger after iter cap and sync trailing lines');
"""))

    def test_sync_history_preserves_ansi_and_agy_user_across_seam(self):
        run_node(self._node_harness("""
const pane = new Pane(deck);
pane.room = 'main';
pane.cols = 80;
pane.isAgy = () => true;
const dim = pane.paneSize();

const hist0 = [
  '\\x1b[1;34m> first line of user prompt',
  '  second line in hist',
];
const liveLines = Object.fromEntries(Array.from({ length: 12 }, (_, i) => [i, `live_${i}`]));
setServerHistory(hist0, 2);
pane.frame({
  full: true, lines: liveLines, total: 12, alt: false, wheel: false,
  cols: dim.cols, rows: dim.rows, histSize: 2, cwd: '/', cursor: [0, 0], showCursor: true,
});
pane.screen.scrollTop = 0;
await pane.loadHistory();
pane.screen.scrollTop = 20;

const hist1 = [...hist0, '  wrapped continuation row'];
setServerHistory(hist1, 3);
pane.frame({
  full: false, lines: { 0: 'live_1' }, total: 12, alt: false, wheel: false,
  cols: dim.cols, rows: dim.rows, histSize: 3, cwd: '/', cursor: [0, 0], showCursor: true,
});
await new Promise(r => setTimeout(r, 30));
assert.equal(pane.hist.children.length, 3);
assert.equal(pane.hist.children[2].classList.contains('agy-user'), true, 'wrapped agy-user continuation must keep agy-user class');

const hist2 = [...hist1, '\\x1b[32mGREEN_START', 'GREEN_CONT'];
setServerHistory(hist2, 5);
pane.frame({
  full: false, lines: { 0: 'live_2' }, total: 12, alt: false, wheel: false,
  cols: dim.cols, rows: dim.rows, histSize: 5, cwd: '/', cursor: [0, 0], showCursor: true,
});
await new Promise(r => setTimeout(r, 30));
const hist3 = [...hist2, 'GREEN_CONT_2'];
setServerHistory(hist3, 6);
pane.frame({
  full: false, lines: { 0: 'live_3' }, total: 12, alt: false, wheel: false,
  cols: dim.cols, rows: dim.rows, histSize: 6, cwd: '/', cursor: [0, 0], showCursor: true,
});
await new Promise(r => setTimeout(r, 30));
const contNode = pane.hist.children[5];
assert.ok(contNode.children.some(c => c.style?.color === 'var(--c2)'), 'wrapped ANSI continuation must keep green color');
"""))

    def test_swipe1_touch_drag_accumulates_delta_across_async_history_load(self):
        run_node(self._node_harness("""
const pane = new Pane(deck);
pane.room = 'room-1';
pane.cols = 45;
pane.isAgy = () => true;
const dim = pane.paneSize();

const liveLines = Object.fromEntries(Array.from({ length: 10 }, (_, i) => [i, `live_${i}`]));
const histLines = Array.from({ length: 40 }, (_, i) => `hist_${i}`);
setServerHistory(histLines, 40);
pane.frame({
  full: true, lines: liveLines, total: 10, alt: false, wheel: false,
  cols: dim.cols, rows: dim.rows, histSize: 40, cwd: '/', cursor: [0, 0], showCursor: true,
});
assert.equal(pane.screen.scrollHeight, pane.screen.clientHeight, 'Swipe 1 starts with zero overflow');

let releaseFetch = null;
setOnHistoryFetch(() => new Promise(r => { releaseFetch = r; }));

pane.screen.dispatchEvent({ type: 'touchstart', touches: [{ clientY: 100 }] });
pane.screen.dispatchEvent({ type: 'touchmove', touches: [{ clientY: 130 }] });
assert.ok(releaseFetch, 'dragging > 24px must trigger loadHistory');
pane.screen.dispatchEvent({ type: 'touchmove', touches: [{ clientY: 200 }] });
pane.screen.dispatchEvent({ type: 'touchmove', touches: [{ clientY: 300 }] });
pane.screen.dispatchEvent({ type: 'touchend', touches: [] });

releaseFetch();
await new Promise(r => setTimeout(r, 20));

assert.equal(pane.hist.children.length, 40, 'history must be populated');
const expectedScrollTop = pane.screen.scrollHeight - pane.screen.clientHeight - 200;
assert.equal(pane.screen.scrollTop, expectedScrollTop, `Swipe 1 must scroll by full 200px drag, got scrollTop=${pane.screen.scrollTop} expected=${expectedScrollTop}`);

pane.clearHistory();
pane.screen.scrollTop = 0;
let releaseFetch2 = null;
setOnHistoryFetch(() => new Promise(r => { releaseFetch2 = r; }));
pane.screen.dispatchEvent({ type: 'touchstart', touches: [{ clientY: 100 }] });
pane.screen.dispatchEvent({ type: 'touchmove', touches: [{ clientY: 130 }] });
releaseFetch2();
await new Promise(r => setTimeout(r, 20));
const afterLoadTop = pane.screen.scrollTop;
pane.screen.dispatchEvent({ type: 'touchmove', touches: [{ clientY: 210 }] });
pane.screen.dispatchEvent({ type: 'touchend', touches: [] });
assert.equal(pane.screen.scrollTop, afterLoadTop - 80, 'continued drag after loadHistory resolves must keep scrolling');

const wheelDeltas = [];
pane.alt = true;
pane.onWheel = e => wheelDeltas.push(e.deltaY);
pane.screen.dispatchEvent({ type: 'touchstart', touches: [{ clientY: 200 }] });
pane.screen.dispatchEvent({ type: 'touchmove', touches: [{ clientY: 170 }] });
pane.screen.dispatchEvent({ type: 'touchend', touches: [] });
assert.deepEqual(wheelDeltas, [30], 'alt=1 touchmove must still send deltaY to onWheel');
"""))

    def test_resize_hist_drop_does_not_wipe_scrolled_history(self):
        run_node(self._node_harness("""
const pane = new Pane(deck);
pane.room = 'room-1';
pane.cols = 80;
pane.isAgy = () => true;
const dim = pane.paneSize();

const hist0 = Array.from({ length: 30 }, (_, i) => `H_${i}`);
const live0 = Object.fromEntries(Array.from({ length: 10 }, (_, i) => [i, `L_${i}`]));
setServerHistory(hist0, 30);
pane.frame({
  full: true, lines: live0, total: 10, alt: false, wheel: false,
  cols: dim.cols, rows: dim.rows, histSize: 30, cwd: '/', cursor: [0, 0], showCursor: true,
});
pane.screen.scrollTop = 0;
await pane.loadHistory();
pane.screen.scrollTop = 240;
assert.equal(pane.hist.children.length, 30);
assert.equal(pane.histAtSize, 30);

pane.resizeInFlight = true;
pane.frame({
  full: true, lines: live0, total: 10, alt: false, wheel: false,
  cols: dim.cols, rows: dim.rows, histSize: 0, cwd: '/', cursor: [0, 0], showCursor: true,
});
assert.equal(pane.hist.children.length, 30, 'resizeInFlight + histSize drop must not wipe .hist');
assert.equal(pane.screen.scrollTop, 240, 'scrollTop must stay preserved');

setServerHistory([], 0);
pane.screen.scrollTop = 0;
pane.screen.dispatchEvent({ type: 'scroll' });
await new Promise(r => setTimeout(r, 20));
assert.equal(pane.hist.children.length, 30, 'scrolling to top after CSI 3J rebase must preserve rescued .hist');
assert.equal(pane.historyExhausted(), true, 'pane should mark history exhausted for current frameSeq');
setServerHistory(hist0, 30);
pane.screen.scrollTop = 240;

pane.resizeInFlight = false;
pane.histAtSize = 30;
pane.frame({
  full: false, lines: { 0: 'L_0_resized' }, total: 10, alt: false, wheel: false,
  cols: Math.max(20, dim.cols - 10), rows: dim.rows + 2, histSize: 28, cwd: '/', cursor: [0, 0], showCursor: true,
});
assert.equal(pane.hist.children.length, 30, 'post-resize histSize shrink must not wipe .hist');
assert.equal(pane.screen.scrollTop, 240, 'scrollTop must stay preserved after resize');
assert.equal(pane.histAtSize, 28, 'histAtSize must rebase to new post-resize histSize');

pane.frame({
  full: false, lines: { 0: 'L_settled' }, total: 10, alt: false, wheel: false,
  cols: dim.cols, rows: dim.rows, histSize: 28, cwd: '/', cursor: [0, 0], showCursor: true,
});
pane.lastResizeAt = 0;
pane.frame({
  full: false, lines: { 0: 'L_cleared' }, total: 10, alt: false, wheel: false,
  cols: dim.cols, rows: dim.rows, histSize: 0, cwd: '/', cursor: [0, 0], showCursor: true,
});
assert.equal(pane.hist.children.length, 0, 'non-resize histSize drop should still clear .hist');
"""))


if __name__ == "__main__":
    unittest.main()
