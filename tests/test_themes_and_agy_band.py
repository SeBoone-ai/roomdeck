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
const ctx = vm.createContext({{
  document: {{ documentElement: docEl }},
  localStorage: {{ getItem: () => null, setItem: () => {{}} }},
  addEventListener: () => {{}},
}});
vm.runInContext(fs.readFileSync({themes_js!r}, 'utf8'), ctx);
const t = vm.runInContext('({{ THEMES, LEGACY_THEMES, resolveThemeName, applyTheme }})', ctx);

const expected = ['cursor-dark', 'vscode-dark', 'navy', 'tokyo', 'mocha', 'nord', 'light', 'paper'];
assert.deepEqual(Object.keys(t.THEMES), expected);
for (const k of expected) {{
  const th = t.THEMES[k];
  assert.equal(th.palette.length, 16, `${{k}} palette length`);
  for (const field of ['surfaceSide', 'surfacePane', 'surfaceElevated', 'surfaceCode', 'frame', 'line', 'borderSubtle', 'mutedFg', 'codeFg', 'bubbleUser', 'accent', 'accentFg', 'ok', 'warn', 'danger', 'dangerFg', 'approval']) {{
    assert.ok(th[field], `${{k}}.${{field}} missing`);
  }}
}}

assert.equal(t.resolveThemeName(null), 'cursor-dark');
assert.equal(t.resolveThemeName('black'), 'cursor-dark');
assert.equal(t.resolveThemeName('solarized'), 'navy');
assert.equal(t.resolveThemeName('vscode-dark'), 'vscode-dark');

const paper = t.THEMES.paper;
assert.equal(paper.colorScheme, 'light');
assert.equal(t.THEMES.light.colorScheme, 'light');

t.applyTheme('paper');
assert.equal(docEl.style.colorScheme, 'light');
assert.equal(props.get('--bg'), '#faf6ee');
assert.equal(props.get('--surface-side-x'), '#efe9dd');
assert.equal(props.get('--c8bg'), '#e6dccb');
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
