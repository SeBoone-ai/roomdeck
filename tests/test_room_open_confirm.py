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


class RoomOpenConfirmTests(unittest.TestCase):
    def test_confirm_dialog_markup_exists(self):
        html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="confirm-dialog"', html)
        self.assertIn('id="confirm-dlg-ok"', html)
        self.assertIn('id="confirm-dlg-cancel"', html)

    def test_closed_room_asks_confirmation_before_opening(self):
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
  const listeners = new Map();
  const children = [];
  let text = '';
  const node = {{
    tagName: tag.toUpperCase(),
    id: '',
    hidden: false,
    disabled: false,
    open: false,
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
    addEventListener(ev, fn) {{
      if (!listeners.has(ev)) listeners.set(ev, []);
      listeners.get(ev).push(fn);
    }},
    removeEventListener(ev, fn) {{
      const list = listeners.get(ev);
      if (list) listeners.set(ev, list.filter(x => x !== fn));
    }},
    dispatchEvent(ev) {{
      for (const fn of (listeners.get(ev.type) || [])) fn(ev);
    }},
    showModal() {{ this.open = true; }},
    close() {{ this.open = false; this.dispatchEvent({{ type: 'close' }}); }},
    focus() {{}},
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

const dlg = makeNode('dialog');
const titleEl = makeNode('h2');
const bodyEl = makeNode('p');
const okBtn = makeNode('button');
const cancelBtn = makeNode('button');
const nodes = {{
  'v-room': makeNode('div'),
  'v-remind': makeNode('div'),
  'room-badge': makeNode('span'),
  'remind-badge': makeNode('span'),
  't-room': makeNode('button'),
  'confirm-dialog': dlg,
  'confirm-dlg-title': titleEl,
  'confirm-dlg-body': bodyEl,
  'confirm-dlg-ok': okBtn,
  'confirm-dlg-cancel': cancelBtn,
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

let openedRoles = [];
deck.openFixed = async role => {{ openedRoles.push(role); }};
deck.conductor = true;
deck.rooms = [
  {{ name: 'main', room: true, label: 'Talk', state: 'input', client: 'claude', session_ref: 's0' }},
];
deck.asks = [];
deck.panes = [];

deck.renderRoomView(new Set(), Object.fromEntries(deck.rooms.map(r => [r.name, r])));
const stoppedRow = nodes['v-room'].children.find(c => c.classList?.contains('is-stopped'));
assert.ok(stoppedRow, 'stopped conductor row must exist');

// 1. Clicking stopped row opens confirm dialog; Cancel does NOT open the room.
const pCancel = stoppedRow.onclick();
assert.equal(dlg.open, true, 'confirm dialog must open before starting stopped room');
assert.match(titleEl.textContent, /conductor/i);
cancelBtn.onclick();
await pCancel;
assert.deepEqual(openedRoles, [], 'canceling must not open the room');

// 2. Clicking stopped row and confirming OK DOES open the room.
const pOk = stoppedRow.onclick();
assert.equal(dlg.open, true);
okBtn.onclick();
await pOk;
assert.deepEqual(openedRoles, ['conductor']);
""")


if __name__ == "__main__":
    unittest.main()
