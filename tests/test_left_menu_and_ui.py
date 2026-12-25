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


class LeftMenuAndUiTests(unittest.TestCase):
    def test_tabs_fill_full_width_and_compact_usage_css(self):
        css = (STATIC_DIR / "deck.css").read_text(encoding="utf-8")
        html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        self.assertIn(".tabs.tabs-2", css)
        self.assertRegex(css, r"\.tabs\.tabs-2\s*\{[^}]*grid-template-columns:\s*repeat\(2,\s*1fr\)")
        self.assertIn("#v-room .fold-toggle", css)
        self.assertIn("#v-room .item.child-room", css)
        self.assertIn(".is-pressing", css)
        # Tab icons carry explicit dimensions.
        self.assertRegex(html, r'<svg class="tab-ico"[^>]*width="14"[^>]*height="14"')

    def test_fold_work_rooms_under_conductor_and_toggle(self):
        themes_js = str(STATIC_DIR / "themes.js")
        display_js = str(STATIC_DIR / "display.js")
        deck_js = str(STATIC_DIR / "deck.js")
        run_node(f"""
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

function makeNode(tag = 'div', cls = '') {{
  const classes = new Set(cls ? cls.split(/\\s+/).filter(Boolean) : []);
  const attrs = new Map();
  const children = [];
  let text = '';
  let html = '';
  const node = {{
    tagName: tag.toUpperCase(),
    id: '',
    hidden: false,
    disabled: false,
    title: '',
    scrollTop: 0,
    children,
    style: {{ setProperty() {{}}, removeProperty() {{}} }},
    dataset: {{}},
    classList: {{
      add(c) {{ classes.add(c); }},
      remove(c) {{ classes.delete(c); }},
      toggle(c, force) {{
        if (force === undefined) {{ if (classes.has(c)) {{ classes.delete(c); return false; }} classes.add(c); return true; }}
        if (force) classes.add(c); else classes.delete(c);
        return Boolean(force);
      }},
      contains(c) {{ return classes.has(c); }},
    }},
    get className() {{ return [...classes].join(' '); }},
    set className(v) {{ classes.clear(); for (const c of String(v).split(/\\s+/).filter(Boolean)) classes.add(c); }},
    setAttribute(k, v) {{ attrs.set(k, String(v)); }},
    getAttribute(k) {{ return attrs.has(k) ? attrs.get(k) : null; }},
    removeAttribute(k) {{ attrs.delete(k); }},
    appendChild(c) {{ children.push(c); return c; }},
    insertBefore(c, ref) {{ const i = children.indexOf(ref); if (i < 0) children.push(c); else children.splice(i, 0, c); return c; }},
    append(...cs) {{ for (const c of cs) children.push(c); }},
    querySelector(sel) {{
      for (const c of children) {{
        if (sel.startsWith('.') && c.classList?.contains(sel.slice(1))) return c;
        const hit = c.querySelector?.(sel);
        if (hit) return hit;
      }}
      return null;
    }},
    querySelectorAll(sel) {{
      const out = [];
      for (const c of children) {{
        if (sel.startsWith('.') && c.classList?.contains(sel.slice(1))) out.push(c);
        if (c.querySelectorAll) out.push(...c.querySelectorAll(sel));
      }}
      return out;
    }},
    set innerHTML(v) {{ html = String(v); }},
    get innerHTML() {{ return html; }},
    set textContent(v) {{ children.length = 0; text = String(v); }},
    get textContent() {{
      if (!children.length) return text;
      return children.map(c => c.nodeType === 3 ? c.data : c.textContent).join('');
    }},
  }};
  return node;
}}

const nodes = {{
  'v-room': makeNode('div'),
  'v-remind': makeNode('div'),
  'room-badge': makeNode('span'),
  'remind-badge': makeNode('span'),
  't-room': makeNode('button'),
  'usage': makeNode('div'),
}};
const storage = new Map();
const ctx = vm.createContext({{
  document: {{
    documentElement: makeNode('html'),
    getElementById: id => nodes[id] || null,
    createElement: tag => makeNode(tag),
    createTextNode: data => ({{ nodeType: 3, data }}),
    addEventListener: () => {{}},
  }},
  window: {{}},
  localStorage: {{
    getItem: k => (storage.has(k) ? storage.get(k) : null),
    setItem: (k, v) => storage.set(k, String(v)),
  }},
  sessionStorage: {{ getItem: () => 'win-1', setItem: () => {{}} }},
  location: {{ search: '' }},
  URLSearchParams,
  innerWidth: 1280,
  matchMedia: () => ({{ matches: false, addEventListener: () => {{}} }}),
  devicePixelRatio: 1,
  addEventListener: () => {{}},
  crypto: {{ randomUUID: () => 'u1' }},
}});
vm.runInContext(fs.readFileSync({themes_js!r}, 'utf8'), ctx);
vm.runInContext(fs.readFileSync({display_js!r}, 'utf8'), ctx);
const deckSrc = fs.readFileSync({deck_js!r}, 'utf8').replace(/\\ndeck\\.init\\(\\);\\s*$/, '\\n');
vm.runInContext(deckSrc, ctx);
const deck = vm.runInContext('deck', ctx);

deck.conductor = true;
deck.rooms = [
  {{ name: 'main', room: true, label: 'Talk', state: 'input', client: 'claude', session_ref: 's0' }},
  {{ name: 'conductor', room: true, label: 'Conductor', state: 'input', client: 'claude', session_ref: 's1' }},
  {{ name: 'room-1', room: true, label: 'Idle task', state: 'standby', client: 'claude', session_ref: 's2' }},
  {{ name: 'room-2', room: true, label: 'Waiting task', state: 'approval', client: 'claude', session_ref: 's3' }},
];
deck.asks = [];
deck.panes = [];

const byName = Object.fromEntries(deck.rooms.map(r => [r.name, r]));
deck.renderRoomView(new Set(), byName);

// In conductor mode, idle work rooms fold under conductor by default; toggle expands them.
const toggle = nodes['v-room'].querySelector('.fold-toggle');
assert.ok(toggle, 'fold-toggle button must exist on conductor row');
assert.equal(toggle.getAttribute('aria-expanded'), 'false');

const childRowsFolded = nodes['v-room'].querySelectorAll('.child-room');
assert.ok(childRowsFolded.every(r => !r.textContent.includes('Idle task')), 'idle work room should be hidden when folded');

// Clicking toggle expands all work rooms.
toggle.onclick({{ stopPropagation() {{}} }});
deck.renderRoomView(new Set(), byName);
const toggleAfter = nodes['v-room'].querySelector('.fold-toggle');
assert.equal(toggleAfter.getAttribute('aria-expanded'), 'true');
const childRowsExpanded = nodes['v-room'].querySelectorAll('.child-room');
assert.equal(childRowsExpanded.length, 2, 'both work rooms should appear when unfolded');
""")


if __name__ == "__main__":
    unittest.main()
