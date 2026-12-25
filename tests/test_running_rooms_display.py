import pathlib
import subprocess
import unittest

from roomdeck.chatlog import claude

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


class RunningRoomsDisplayTests(unittest.TestCase):
    def test_claude_idle_compacted_closes_open_turn(self):
        p = claude.Parser()
        p.feed({"type": "user", "message": {"content": "run tests"}})
        self.assertTrue(p.open_turn)
        p.feed({"type": "system", "subtype": "compact_boundary", "compactMetadata": {"trigger": "manual"}})
        self.assertFalse(p.open_turn)

        # Compact summary injected as user record must not reopen turn.
        ev = p.feed({"type": "user", "isCompactSummary": True, "message": {"content": "summary"}})
        self.assertEqual(ev, [])
        self.assertFalse(p.open_turn)

        # Informational compacted_while_away closes turn.
        p.feed({"type": "user", "message": {"content": "hello"}})
        self.assertTrue(p.open_turn)
        p.feed({"type": "system", "subtype": "informational", "tag": "compacted_while_away"})
        self.assertFalse(p.open_turn)

    def test_running_rooms_visible_when_folded_and_header_count_accurate(self):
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
    set innerHTML(v) {{ this._html = String(v); }},
    get innerHTML() {{ return this._html || ''; }},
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
  'remind-badge': makeNode('span'),
  't-room': makeNode('button'),
}};
const ctx = vm.createContext({{
  document: {{
    documentElement: makeNode('html'),
    getElementById: id => nodes[id] || null,
    createElement: tag => makeNode(tag),
    createTextNode: data => ({{ nodeType: 3, data }}),
    addEventListener: () => {{}},
  }},
  window: {{}},
  localStorage: {{ getItem: () => null, setItem: () => {{}} }},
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
  {{ name: 'main', room: true, label: 'Talk', state: 'working', client: 'claude', session_ref: 's0' }},
  {{ name: 'conductor', room: true, label: 'Conductor', state: 'working', client: 'claude', session_ref: 's1' }},
  {{ name: 'room-1', room: true, label: 'Active build', state: 'working', client: 'claude', session_ref: 's2' }},
  {{ name: 'room-2', room: true, label: 'Blocked build', state: 'working', client: 'claude', session_ref: 's3', pendingAction: {{ id: 'a1', kind: 'permission_approval' }} }},
  {{ name: 'room-3', room: true, label: 'Idle task', state: 'standby', client: 'claude', session_ref: 's4' }},
];
deck.asks = [];
deck.panes = [];

assert.equal(typeof deck.isRowWorking, 'function');
assert.equal(deck.workingWorkRooms().length, 1, 'only room-1 is genuinely working (main/conductor/blocked/idle excluded)');

const byName = Object.fromEntries(deck.rooms.map(r => [r.name, r]));
deck.renderRoomView(new Set(), byName);

// Header shows working count badge.
const workingPill = nodes['v-room'].querySelector('.working-count');
assert.ok(workingPill, 'working-count pill must appear in Local header');
assert.match(workingPill.textContent, /1/);

// Even though conductor is folded by default, running room-1 stays visible while idle room-3 stays hidden.
const childRows = nodes['v-room'].querySelectorAll('.child-room');
assert.ok(childRows.some(r => r.textContent.includes('Active build')), 'running work room must remain visible when folded');
assert.ok(childRows.every(r => !r.textContent.includes('Idle task')), 'idle work room must remain hidden when folded');
""")


if __name__ == "__main__":
    unittest.main()
