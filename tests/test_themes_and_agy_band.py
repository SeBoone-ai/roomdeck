import pathlib
import subprocess
import unittest

STATIC_DIR = pathlib.Path(__file__).resolve().parents[1] / "roomdeck" / "static"


def run_node(script: str) -> None:
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(f"node exited {proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")


class ThemesAndAgyBandTests(unittest.TestCase):
    def test_themes_palette_and_light_vars(self):
        themes_js = str(STATIC_DIR / "themes.js")
        fx_js = str(STATIC_DIR / "theme-fx.js")
        run_node(f"""
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

const props = new Map();
const docEl = {{
  style: {{
    colorScheme: '',
    setProperty(k, v) {{ props.set(k, v); }},
    removeProperty(k) {{ props.delete(k); }},
  }},
}};
function makeEl(tag) {{
  return {{
    tagName: tag.toUpperCase(),
    label: '',
    value: '',
    textContent: '',
    children: [],
    style: {{ cssText: '' }},
    attrs: {{}},
    setAttribute(k, v) {{ this.attrs[k] = v; }},
    append(...cs) {{ this.children.push(...cs); }},
    replaceChildren(...cs) {{ this.children = [...cs]; }},
    animate() {{ return {{}}; }},
    remove() {{}},
  }};
}}
let reducedMotion = false;
const storage = new Map();
const ctx = vm.createContext({{
  document: {{
    documentElement: docEl,
    createElement: makeEl,
  }},
  localStorage: {{
    getItem: k => (storage.has(k) ? storage.get(k) : null),
    setItem: (k, v) => storage.set(k, String(v)),
  }},
  matchMedia: () => ({{ matches: reducedMotion }}),
  addEventListener: () => {{}},
  setTimeout: (fn) => {{ fn(); return 1; }},
  Date,
  Math,
}});
vm.runInContext(fs.readFileSync({themes_js!r}, 'utf8'), ctx);
vm.runInContext(fs.readFileSync({fx_js!r}, 'utf8'), ctx);
const t = vm.runInContext('({{ THEMES, LEGACY_THEMES, RoomThemes, RoomFx, resolveThemeName, applyTheme }})', ctx);

const expected = [
  'cursor-dark', 'tokyo', 'dracula', 'navy', 'one-dark-pro', 'nord', 'mocha', 'everforest',
  'light', 'catppuccin-latte', 'github-light', 'vercel-light', 'solarized-light', 'paper',
  'kanagawa', 'matcha', 'sakura', 'kissaten', 'kawaii', 'dopagaki',
];
assert.deepEqual(Object.keys(t.THEMES), expected);
assert.equal(Object.keys(t.RoomThemes.CATALOG).length, 20);
assert.deepEqual([...t.RoomThemes.GROUPS], ['Dark', 'Light', 'Wa-Modern']);

for (const k of expected) {{
  const th = t.THEMES[k];
  assert.equal(th.palette.length, 16, `${{k}} palette length`);
  for (const field of ['surfaceSide', 'surfacePane', 'surfaceElevated', 'surfaceCode', 'frame', 'line', 'borderSubtle', 'mutedFg', 'codeFg', 'bubbleUser', 'accent', 'accentFg', 'ok', 'warn', 'danger', 'dangerFg', 'approval']) {{
    assert.ok(th[field], `${{k}}.${{field}} missing`);
  }}
  const pv = t.RoomThemes.pageVars(k);
  assert.ok(pv['--bg'] && pv['--lane-build'] && pv['--pill-done'], `${{k}} pageVars`);
}}

assert.equal(t.resolveThemeName(null), 'cursor-dark');
assert.equal(t.resolveThemeName('black'), 'cursor-dark');
assert.equal(t.resolveThemeName('solarized'), 'navy');
assert.equal(t.resolveThemeName('vscode-dark'), 'vscode-dark');
assert.equal(t.resolveThemeName('constructor'), 'cursor-dark');
assert.equal(t.resolveThemeName('__proto__'), 'cursor-dark');
assert.equal(t.resolveThemeName('not-a-theme'), 'cursor-dark');

// Contrast check >= 4.5 for fg/bg and muted/bg on all 20 themes
function lum(hex) {{
  const rgb = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map(c => (c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4)));
  return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2];
}}
function contrast(a, b) {{
  const [l1, l2] = [lum(a), lum(b)].sort((x, y) => y - x);
  return (l1 + 0.05) / (l2 + 0.05);
}}
for (const [id, entry] of Object.entries(t.RoomThemes.CATALOG)) {{
  assert.ok(contrast(entry.core.fg, entry.core.bg) >= 4.5, `${{id}} fg/bg contrast`);
  assert.ok(contrast(entry.core.muted, entry.core.bg) >= 4.5, `${{id}} muted/bg contrast`);
  assert.ok(contrast(entry.core.ok, entry.core.bg) >= 4.5, `${{id}} ok/bg contrast`);
  assert.ok(contrast(entry.core.danger, entry.core.bg) >= 4.5, `${{id}} danger/bg contrast`);
}}

// fillSelect shows 20 in 3 groups by default, and includes vscode-dark only when stored
const sel1 = makeEl('select');
t.RoomThemes.fillSelect(sel1, 'cursor-dark');
assert.equal(sel1.children.length, 3);
assert.equal(sel1.children.reduce((n, g) => n + g.children.length, 0), 20);
const sel2 = makeEl('select');
t.RoomThemes.fillSelect(sel2, 'vscode-dark');
assert.equal(sel2.children.length, 4);
assert.equal(sel2.value, 'vscode-dark');

assert.equal(t.THEMES.paper.colorScheme, 'light');
assert.equal(t.THEMES.light.colorScheme, 'light');

t.applyTheme('paper');
assert.equal(docEl.style.colorScheme, 'light');
assert.equal(props.get('--bg'), '#faf6ee');
assert.equal(props.get('--surface-side-x'), '#efe9dd');
assert.equal(props.get('--c8bg'), '#e7e3db');
assert.equal(props.get('--c15'), '#14110e');

t.applyTheme('cursor-dark');
assert.equal(docEl.style.colorScheme, 'dark');
assert.equal(props.get('--bg'), '#1a1a1a');
assert.equal(props.get('--surface-side-x'), '#141414');
assert.equal(props.get('--surface-pane-x'), '#1a1a1a');
assert.equal(props.get('--surface-elevated-x'), '#232323');
assert.equal(props.get('--surface-code-x'), '#141414');
assert.equal(props.has('--c8bg'), false);

t.applyTheme('black');
assert.equal(props.get('--bg'), '#1a1a1a');
assert.equal(props.get('--surface-side-x'), '#141414');

// RoomFx checks
assert.equal(t.RoomFx.profile('cursor-dark'), 'calm');
assert.equal(t.RoomFx.profile('kanagawa'), 'wa');
assert.equal(t.RoomFx.profile('kawaii'), 'kawaii');
assert.equal(t.RoomFx.profile('dopagaki'), 'dopagaki');
assert.equal(t.RoomFx.profile('constructor'), 'calm');

const host = makeEl('div');
reducedMotion = true;
assert.equal(t.RoomFx.burst('dopagaki', 'done', host, 10, 10), null);
assert.equal(t.RoomFx.shake('dopagaki', host), false);
assert.equal(t.RoomFx.press('kawaii', host), false);

reducedMotion = false;
for (let i = 0; i < 10; i++) {{
  t.RoomFx.burst('dopagaki', 'done', host, 10, 10);
}}
assert.equal(t.RoomFx.state().bits, 0);
storage.set('sound', 'false');
assert.equal(t.RoomFx.play('dopagaki', 'done', {{ currentTime: 0 }}), false);
assert.equal(t.RoomFx.safe(() => {{ throw new Error('boom'); }}), null);
""")

    def run_pane_test(self, script):
        themes_js = str(STATIC_DIR / "themes.js")
        display_js = str(STATIC_DIR / "display.js")
        deck_js = str(STATIC_DIR / "deck.js")
        run_node(f"""
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

function makeNode(tag = 'div', cls = '') {{
  const classes = new Set(cls ? cls.split(/\\s+/).filter(Boolean) : []);
  const children = [];
  let text = '';
  const node = {{
    tagName: tag.toUpperCase(),
    children,
    style: {{ setProperty() {{}}, removeProperty() {{}} }},
    dataset: {{}},
    classList: {{
      add(c) {{ classes.add(c); }},
      remove(c) {{ classes.delete(c); }},
      toggle(c, force) {{
        if (force === undefined) {{
          if (classes.has(c)) {{ classes.delete(c); return false; }}
          classes.add(c); return true;
        }}
        if (force) classes.add(c); else classes.delete(c);
        return Boolean(force);
      }},
      contains(c) {{ return classes.has(c); }},
    }},
    get className() {{ return [...classes].join(' '); }},
    set className(v) {{ classes.clear(); for (const c of String(v).split(/\\s+/).filter(Boolean)) classes.add(c); }},
    get childElementCount() {{ return children.length; }},
    get lastChild() {{ return children[children.length - 1] || null; }},
    appendChild(c) {{ children.push(c); return c; }},
    append(...cs) {{ for (const c of cs) children.push(c); }},
    remove() {{}},
    set textContent(v) {{ children.length = 0; text = String(v); }},
    get textContent() {{
      if (!children.length) return text;
      return children.map(c => c.nodeType === 3 ? c.data : c.textContent).join('');
    }},
  }};
  return node;
}}

const ctx = vm.createContext({{
  document: {{
    documentElement: makeNode('html'),
    createElement: tag => makeNode(tag),
    createTextNode: data => ({{ nodeType: 3, data }}),
    createTreeWalker: () => ({{ nextNode: () => false }}),
    addEventListener: () => {{}},
  }},
  window: {{}},
  localStorage: {{ getItem: () => null, setItem: () => {{}} }},
  sessionStorage: {{ getItem: () => 'test-win', setItem: () => {{}} }},
  location: {{ search: '' }},
  URLSearchParams,
  innerWidth: 1280,
  matchMedia: () => ({{ matches: false, addEventListener: () => {{}} }}),
  devicePixelRatio: 1,
  NodeFilter: {{ SHOW_TEXT: 4 }},
  addEventListener: () => {{}},
  crypto: {{ randomUUID: () => 'uuid-1' }},
}});
vm.runInContext(fs.readFileSync({themes_js!r}, 'utf8'), ctx);
vm.runInContext(fs.readFileSync({display_js!r}, 'utf8'), ctx);
const deckSrc = fs.readFileSync({deck_js!r}, 'utf8').replace(/\\ndeck\\.init\\(\\);\\s*$/, '\\n');
vm.runInContext(deckSrc, ctx);
const d = vm.runInContext('({{ BASE, parseLine, isAgyUserSegs, renderLine, Pane }})', ctx);

function makePane(client) {{
  const p = Object.create(d.Pane.prototype);
  p.room = 'r1';
  p.deck = {{ rooms: [{{ name: 'r1', client }}] }};
  p.live = makeNode('div', 'live');
  p.dock = makeNode('div', 'dock');
  p.keys = [];
  p.dockStart = 0;
  p.alt = false;
  p.raw = [
    '\\x1b[1m\\x1b[34m> user prompt\\x1b[0m',
    'AI response',
    '────────────────────',
    '\\x1b[1m\\x1b[34m> active input\\x1b[0m',
    '────────────────────',
  ];
  p.syncMenuMarks = () => {{}};
  return p;
}}

""" + script)

    def test_agy_user_band_detection_and_render(self):
        self.run_pane_test(r"""
const parse = (raw, st) => d.parseLine(raw, st || { ...d.BASE });

// Single-line agy user message
const st1 = { ...d.BASE };
const segs1 = parse('\x1b[1m\x1b[34m> hello agy\x1b[0m', st1);
assert.equal(d.isAgyUserSegs(segs1, false), true);
const ln1 = makeNode('div', 'ln');
d.renderLine(ln1, segs1, true);
assert.equal(ln1.classList.contains('agy-user'), true);
assert.equal(ln1.children[0].className, 'agy-caret');
assert.equal(ln1.children[0].textContent, '>');
assert.equal(ln1.textContent, '> hello agy');

// Multi-line block with blank wrapped line (including trailing default-color padding)
const st2 = { ...d.BASE };
const l1 = parse('\x1b[1m\x1b[34m> first line\x1b[0m', st2);
const l2 = parse('\x1b[1m\x1b[34m  \x1b[0m   ', st2);
const l3 = parse('\x1b[1m\x1b[34m  second line\x1b[0m', st2);
const l4 = parse('', st2);
const l5 = parse('\x1b[1m\x1b[34m  orphan continuation\x1b[0m', st2);
let inBlock = d.isAgyUserSegs(l1, false);
assert.equal(inBlock, true);
inBlock = d.isAgyUserSegs(l2, inBlock);
assert.equal(inBlock, true);
inBlock = d.isAgyUserSegs(l3, inBlock);
assert.equal(inBlock, true);
inBlock = d.isAgyUserSegs(l4, inBlock);
assert.equal(inBlock, false);
inBlock = d.isAgyUserSegs(l5, inBlock);
assert.equal(inBlock, false);

// Non-match on AI text or non-bold-blue lines
assert.equal(d.isAgyUserSegs(parse('\x1b[34m> not bold\x1b[0m'), false), false);
assert.equal(d.isAgyUserSegs(parse('\x1b[1m\x1b[32m> green\x1b[0m'), false), false);
assert.equal(d.isAgyUserSegs(parse('normal AI output'), false), false);

// Pane.render renders all lines into live and skips non-agy panes
const agyPane = makePane('agy');
agyPane.render();
assert.equal(agyPane.live.children[0].classList.contains('agy-user'), true);
assert.equal(agyPane.live.children[1].classList.contains('agy-user'), false);

const agyArgonPane = makePane('agy-argon');
agyArgonPane.render();
assert.equal(agyArgonPane.live.children[0].classList.contains('agy-user'), true);

const claudePane = makePane('claude');
claudePane.render();
assert.equal(claudePane.live.children[0].classList.contains('agy-user'), false);

// Start-of-line state change re-renders following line
const stPane = makePane('claude');
stPane.raw = ['\x1b[31mred', 'cont\x1b[0m'];
stPane.render();
assert.equal(stPane.live.children[1].children[0].style.color, 'var(--c1)');
stPane.raw = ['\x1b[32mgreen', 'cont\x1b[0m'];
stPane.render();
assert.equal(stPane.live.children[1].children[0].style.color, 'var(--c2)');
""")

    def test_agy_indexed_colors_in_pane(self):
        self.run_pane_test(r"""
const pane = makePane('agy');
const samples = [
  ['38;5;189', 'var(--fg)'], ['38;5;114', 'var(--c2)'],
  ['38:5:146', 'var(--muted)'], ['38;5;221', 'var(--c3)'],
  ['38;5;238', 'var(--line)'], ['38;5;111;48;5;236', 'var(--c4)', 'var(--frame)'],
  ['38;5;250;48:5:246', 'var(--fg)', 'var(--c8bg, var(--frame))'],
];
pane.raw = samples.map(([params]) => '\x1b[' + params + 'mtext\x1b[0m');
pane.render();
for (const [i, [params, fg, bg]] of samples.entries()) {
  const style = pane.live.children[i].children[0].style;
  assert.equal(style.color, fg, params);
  assert.equal(style.background, bg, params);
}
const other = makePane('claude');
other.raw = [pane.raw[5]];
other.render();
assert.equal(other.live.children[0].children[0].style.color, 'rgb(135,175,255)');
assert.equal(other.live.children[0].children[0].style.background, 'rgb(48,48,48)');
""")

    def test_agy_indexed_prompt_and_continuation(self):
        self.run_pane_test(r"""
const pane = makePane('agy');
pane.raw = [
  '\x1b[1;38;5;111m> prompt', '  continuation\x1b[0m', '  reply',
  '\x1b[1;94m> bright blue\x1b[0m', '\x1b[1;38;2;135;175;255m> RGB\x1b[0m',
  '\x1b[1;38;5;111;48;5;236m> code\x1b[0m',
];
pane.render();
assert.deepEqual(pane.live.children.map(row => row.classList.contains('agy-user')),
                 [true, true, false, true, true, false]);
assert.equal(pane.live.children[0].children[0].className, 'agy-caret');
""")

    def test_agy_intercom_and_progress_no_folds(self):
        self.run_pane_test(r"""
const pane = makePane('agy');
pane.raw = ['> [intercom→peer] notice', '  details', 'reply',
            '● Running checks', '○ Scheduling work', '⠋ Working', 'done'];
pane.render();
const rows = pane.live.children;
assert.deepEqual(rows.map(row => row.classList.contains('fold-hide')),
                 [false, false, false, false, false, false, false]);
assert.equal(rows[0].classList.contains('fold-head'), false);
assert.equal(rows[3].classList.contains('fold-head'), false);
""")
