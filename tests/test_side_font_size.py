import html
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

STATIC_DIR = Path(__file__).resolve().parents[1] / "roomdeck" / "static"
CHROME = shutil.which("google-chrome") or shutil.which("chromium")


def run_node(script: str) -> str:
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if proc.returncode != 0:
        raise AssertionError(f"node exited {proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
    return proc.stdout


def fixture_html() -> str:
    raw = (STATIC_DIR / "index.html").read_text(encoding="utf-8").replace('"static/', f'"{STATIC_DIR.as_uri()}/')
    asset = (STATIC_DIR / "deck.js").read_text(encoding="utf-8").removesuffix("deck.init();\n")
    start = raw.index("<script src=", raw.index("chat.js"))
    end = raw.index("</script>", start) + len("</script>")
    setup = """
window.fetch = async () => ({ ok: false, status: 503, json: async () => ({}) });
deck.init();
const pane = deck.active;
if (!isMobile()) {
  const right = deck.split(pane, 'right');
  deck.root.a.el.style.flex = '0 0 300px';
  right.room = 'main';
  right.select.innerHTML = '<option value="main">Talk</option>';
  right.applyFont();
  deck.setActive(pane);
}
pane.showMenu();
deck.rooms = [
  {name: 'main', room: true, state: 'working'},
  {name: 'room-1', room: true, label: 'Sample Room', state: 'input'},
  {name: 'room-2', room: true, label: '長いルーム名の表示確認テスト案件で横はみ出しを防ぐ確認', state: 'working'},
  {name: 'room-3', room: true, label: 'Room Three', state: 'standby'},
  {name: 'room-4', room: true, label: 'Room Four', state: 'working'},
  {name: 'room-5', room: true, label: 'Room Five', state: 'input'},
  {name: 'room-6', room: true, label: 'Room Six', state: 'working'},
  {name: 'room-7', room: true, label: 'Room Seven', state: 'standby'},
  {name: 'room-8', room: true, label: 'Room 8', state: 'standby'},
  {name: 'room-9', room: true, label: 'Room 9', state: 'standby'},
  {name: 'room-10', room: true, label: 'Room 10', state: 'standby'},
  {name: 'room-11', room: true, label: 'Room 11', state: 'standby'},
  {name: 'room-12', room: true, label: 'Room 12', state: 'standby'},
  {name: 'room-13', room: true, label: 'Room 13', state: 'standby'},
  {name: 'room-14', room: true, label: 'Room 14', state: 'standby'},
  {name: 'room-15', room: true, label: 'Room 15', state: 'standby'},
  {name: 'room-16', room: true, label: 'Room 16', state: 'standby'},
  {name: 'room-17', room: true, label: 'Room 17', state: 'standby'},
  {name: 'room-18', room: true, label: 'Room 18', state: 'standby'},
  {name: 'room-19', room: true, label: 'Room 19', state: 'standby'},
  {name: 'room-20', room: true, label: 'Room 20', state: 'standby'},
  {name: 'room-21', room: true, label: 'Room 21', state: 'standby'},
];
deck.asks = [
  {id: 'c1', title: 'Sample Case Title', project: 'Proj', status: '返事待ち', updated_at: '2026-12-07T00:00:00Z'},
];
renderUsage({agents: [
  {name: 'Claude', label: 'Claude (main)', ok: true, windows: [{win: '5h', pct: 40, reset: Date.now() / 1000 + 3600}, {win: '7d', pct: 25, reset: Date.now() / 1000 + 86400}]},
  {name: 'Codex', label: 'Codex (sub)', ok: true, windows: [{win: '5h', pct: 15, reset: Date.now() / 1000 + 5400}]},
  {name: 'Grok', label: 'Grok (extra)', ok: true, windows: [{win: '5h', pct: 60, reset: Date.now() / 1000 + 1800}]},
]});
renderLoad({cpu: 12, memory: 45, diskFreeGb: 55});
deck.renderRoomView(new Set(['main', 'room-2']), Object.fromEntries(deck.rooms.map(r => [r.name, r])));
"""
    return raw[:start] + "<script>" + asset + "\n" + setup + "</script>" + raw[end:]


class SideFontSizeUnitTests(unittest.TestCase):
    def test_menu_font_controls_moved_to_tab_and_numeric_removed(self):
        index = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        css = (STATIC_DIR / "deck.css").read_text(encoding="utf-8")
        for forbidden in ('id="side-fs-down"', 'id="side-fs-val"', 'id="side-fs-up"', "side-fs-group"):
            self.assertNotIn(forbidden, index)
        self.assertNotIn(".pane.menu-pane .tab .fs-group", css)
        self.assertIn(".tab .tab-spacer", css)
        self.assertIn(".mobile-mode .pane.menu-pane .tab .fs-val { display: none; }", css)

    def test_side_font_state_clamp_and_persistence(self):
        themes_js = json.dumps(str(STATIC_DIR / "themes.js"))
        display_js = json.dumps(str(STATIC_DIR / "display.js"))
        deck_js = json.dumps(str(STATIC_DIR / "deck.js"))
        run_node(f"""
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

function makeNode(tag = 'div', cls = '') {{
  const props = new Map();
  const node = {{
    tagName: tag.toUpperCase(),
    children: [],
    className: cls,
    textContent: '',
    hidden: false,
    value: '',
    dataset: {{}},
    options: [],
    style: {{
      setProperty(k, v) {{ props.set(k, String(v)); }},
      getPropertyValue(k) {{ return props.get(k) || ''; }},
      removeProperty(k) {{ props.delete(k); }},
    }},
    classList: {{ add() {{}}, remove() {{}}, toggle() {{}}, contains() {{ return false; }} }},
    setAttribute() {{}},
    getAttribute() {{ return null; }},
    appendChild(c) {{ this.children.push(c); return c; }},
    append(...xs) {{ for (const x of xs) this.appendChild(x); }},
    querySelectorAll() {{ return []; }},
    querySelector() {{ return null; }},
    addEventListener() {{}},
    focus() {{}},
  }};
  return node;
}}

const sideEl = makeNode('aside');
sideEl.id = 'side';
const themePick = makeNode('select');
const soundBtn = makeNode('button');
const ids = {{
  side: sideEl,
  'theme-select': themePick,
  'sound-toggle': soundBtn,
}};
const stored = new Map();
const ctx = vm.createContext({{
  document: {{
    documentElement: makeNode('html'),
    createElement: t => makeNode(t),
    getElementById: id => ids[id] || null,
    querySelectorAll: () => [],
    addEventListener: () => {{}},
  }},
  window: {{ getSelection: () => ({{ isCollapsed: true }}) }},
  addEventListener: () => {{}},
  localStorage: {{
    getItem: k => stored.get(k) ?? null,
    setItem: (k, v) => stored.set(k, String(v)),
    removeItem: k => stored.delete(k),
  }},
  sessionStorage: {{ getItem: () => null, setItem: () => {{}} }},
  location: {{ search: '', pathname: '/' }},
  matchMedia: () => ({{ matches: false, addEventListener: () => {{}} }}),
  ResizeObserver: class {{ observe() {{}} disconnect() {{}} }},
  fetch: async () => ({{ ok: true, json: async () => ({{}}) }}),
  crypto: {{ randomUUID: () => 'test-uuid' }},
  URLSearchParams,
  console,
  setTimeout,
  clearTimeout,
}});
vm.runInContext(fs.readFileSync({themes_js}, 'utf8'), ctx);
vm.runInContext(fs.readFileSync({display_js}, 'utf8'), ctx);
const src = fs.readFileSync({deck_js}, 'utf8').replace(/deck\\.init\\(\\);\\s*$/, '');
vm.runInContext(src, ctx);

vm.runInContext('deck.bindView();', ctx);
assert.equal(vm.runInContext('deck.sideFontSize()', ctx), 12);
assert.equal(sideEl.style.getPropertyValue('--side-fs'), '12px');
assert.equal(sideEl.style.getPropertyValue('--side-scale'), '1');

vm.runInContext(`
  globalThis.__testMenuPane = new Pane(deck);
  globalThis.__testMenuPane.isMenuPane = true;
  globalThis.__testMenuPane.bigger.onclick();
`, ctx);
assert.equal(vm.runInContext('deck.sideFontSize()', ctx), 13);
assert.equal(stored.get('side-font'), '13');

vm.runInContext('globalThis.__testMenuPane.smaller.onclick();', ctx);
assert.equal(vm.runInContext('deck.sideFontSize()', ctx), 12);

vm.runInContext('deck.setSideFont(99);', ctx);
assert.equal(vm.runInContext('deck.sideFontSize()', ctx), 22);
vm.runInContext('deck.setSideFont(2);', ctx);
assert.equal(vm.runInContext('deck.sideFontSize()', ctx), 10);
""")


@unittest.skipUnless(CHROME, "browser verification requires Chrome or Chromium")
class SideFontSizeBrowserTests(unittest.TestCase):
    def test_side_scaling_and_pane_isolation(self):
        script = """
const result = {};
const side = document.getElementById('side');
const item = document.querySelector('#side .view .item');
const secTitle = document.querySelector('#side .sec-title');
const screen = document.querySelector('.pane .screen');
const menuPane = document.querySelector('.pane.menu-pane');
const menuTab = menuPane.querySelector('.tab');
const fsGroup = menuTab.querySelector('.fs-group');
const [down, up] = fsGroup.querySelectorAll('button.size-btn');
const firstSplit = menuTab.querySelector('.split-btn');
const hideBtn = menuTab.querySelector('.hide-btn');
const fsVal = menuTab.querySelector('.fs-val');
const view = document.getElementById('view');
const theme = document.getElementById('theme-select');
const sound = document.getElementById('sound-toggle');

const normalTab = [...document.querySelectorAll('.pane:not(.menu-pane) .tab')][0];
const normalHide = normalTab.querySelector('.hide-btn');
const normalTabRect = normalTab.getBoundingClientRect();
const normalHideRect = normalHide.getBoundingClientRect();

const menuTabRectNarrow = menuTab.getBoundingClientRect();
const fsRect = fsGroup.getBoundingClientRect();
const splitRect = firstSplit.getBoundingClientRect();
const hideRectNarrow = hideBtn.getBoundingClientRect();

deck.root.a.el.style.flex = '0 0 700px';
const menuTabRectWide = menuTab.getBoundingClientRect();
const hideRectWide = hideBtn.getBoundingClientRect();
deck.root.a.el.style.flex = '0 0 300px';

const paneBefore = {
  fs: deck.active.fontSize(),
  computed: parseFloat(getComputedStyle(screen).fontSize),
};
const itemBefore = parseFloat(getComputedStyle(item).fontSize);
const titleBefore = parseFloat(getComputedStyle(secTitle).fontSize);

up.click();
up.click();
const itemAfterUp = parseFloat(getComputedStyle(item).fontSize);
const titleAfterUp = parseFloat(getComputedStyle(secTitle).fontSize);
const paneAfterUp = {
  fs: deck.active.fontSize(),
  computed: parseFloat(getComputedStyle(screen).fontSize),
};

for (let i = 0; i < 20; i++) up.click();
const maxSideFs = deck.sideFontSize();
const sideRect = side.getBoundingClientRect();
const themeRect = theme.getBoundingClientRect();
const soundRect = sound.getBoundingClientRect();
const viewBottomAtMax = view.getBoundingClientRect().bottom;

const middle = document.getElementById('middle');
const trk = document.querySelector('#usage .trk');
const trkW = trk ? trk.getBoundingClientRect().width : 0;
const middleH = middle ? middle.getBoundingClientRect().height : 0;

deck.selectTab('room');
const vRoom = document.getElementById('v-room');
const roomItems = [...document.querySelectorAll('#v-room .item')];
const roomRowsOk = roomItems.length >= 7 && roomItems.every(r => r.getBoundingClientRect().height >= 30);
const roomScrolls = vRoom.scrollHeight > vRoom.clientHeight;
deck.selectTab('remind');

for (let i = 0; i < 20; i++) down.click();
const minSideFs = deck.sideFontSize();

result.ok = Boolean(
  !document.getElementById('side-fs-val') &&
  !document.getElementById('side-fs-down') &&
  !document.getElementById('side-fs-up') &&
  getComputedStyle(fsVal).display === 'none' &&
  fsRect.width > 20 &&
  fsRect.right <= splitRect.left + 2 &&
  Math.abs(menuTabRectNarrow.right - hideRectNarrow.right) <= 16 &&
  Math.abs(menuTabRectWide.right - hideRectWide.right) <= 16 &&
  Math.abs(normalTabRect.right - normalHideRect.right) <= 16 &&
  itemAfterUp > itemBefore &&
  titleAfterUp > titleBefore &&
  paneBefore.fs === paneAfterUp.fs &&
  paneBefore.computed === paneAfterUp.computed &&
  maxSideFs === 22 &&
  minSideFs === 10 &&
  middleH >= 100 &&
  trkW >= 24 &&
  roomRowsOk &&
  roomScrolls &&
  themeRect.right <= sideRect.right + 1 &&
  soundRect.right <= sideRect.right + 1 &&
  viewBottomAtMax <= sideRect.bottom + 1
);
result.stored = localStorage.getItem('side-font');
document.body.dataset.sideFontResult = JSON.stringify(result);
"""
        with tempfile.TemporaryDirectory() as directory:
            page = Path(directory) / "side_font.html"
            page.write_text(fixture_html().replace("</body>", f"<script>{script}</script></body>"), encoding="utf-8")
            proc = subprocess.run(
                [
                    CHROME,
                    "--headless",
                    "--disable-gpu",
                    "--no-first-run",
                    "--disable-background-networking",
                    f"--user-data-dir={directory}/profile",
                    "--window-size=1280,800",
                    "--dump-dom",
                    page.as_uri(),
                ],
                capture_output=True,
                text=True,
                timeout=30,
                check=True,
            )
            marker = 'data-side-font-result="'
            self.assertIn(marker, proc.stdout)
            raw_json = html.unescape(proc.stdout.split(marker, 1)[1].split('"', 1)[0])
            data = json.loads(raw_json)
            self.assertTrue(data["ok"], f"unexpected browser result: {data}")
            self.assertEqual(data["stored"], "10")

    def test_mobile_long_room_name_does_not_push_actions_offscreen(self):
        script = """
deck.selectTab('room');
const up = document.querySelectorAll('.pane.menu-pane .tab .fs-group button.size-btn')[1];
for (let i = 0; i < 20; i++) up.click();
const btns = [...document.querySelectorAll('#v-room .item button')];
const allVisible = btns.length > 0 && btns.every(b => b.getBoundingClientRect().right <= 390 + 1);
document.body.dataset.mobileOverflow = JSON.stringify({count: btns.length, allVisible});
"""
        with tempfile.TemporaryDirectory() as directory:
            page = Path(directory) / "mobile_room.html"
            page.write_text(
                fixture_html().replace(
                    "</head>",
                    "<style>html, body { max-width: 390px; }</style></head>",
                ).replace("</body>", f"<script>{script}</script></body>"),
                encoding="utf-8",
            )
            proc = subprocess.run(
                [
                    CHROME,
                    "--headless",
                    "--disable-gpu",
                    "--no-first-run",
                    "--disable-background-networking",
                    f"--user-data-dir={directory}/profile",
                    "--window-size=390,844",
                    "--dump-dom",
                    page.as_uri(),
                ],
                capture_output=True,
                text=True,
                timeout=30,
                check=True,
            )
            marker = 'data-mobile-overflow="'
            self.assertIn(marker, proc.stdout)
            data = json.loads(html.unescape(proc.stdout.split(marker, 1)[1].split('"', 1)[0]))
            self.assertTrue(data["allVisible"], f"mobile room action buttons overflowed: {data}")


if __name__ == "__main__":
    unittest.main()
