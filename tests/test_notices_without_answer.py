import json
import pathlib
import subprocess
import unittest

from roomdeck import ask_store, server, topics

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


class NoticesWithoutAnswerTests(unittest.TestCase):
    def test_ask_store_and_topics_support_notice_without_answer(self):
        import tempfile
        import os
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp)
            asks_file = state / "asks.json"
            with mock.patch.dict(os.environ, {"ROOMDECK_STATE": str(state), "ROOMDECK_ASKS_PATH": str(asks_file)}):
                self.assertIn("notice", ask_store.KINDS)
                nid = ask_store.submit_notice(
                    {"text": "Backup finished cleanly.", "case": "nightly", "source_task_id": "t-1"},
                    path=asks_file,
                )
                self.assertIsNotNone(nid)
                # Duplicate source_task_id does not create a second notice.
                nid2 = ask_store.submit_notice(
                    {"text": "Backup finished cleanly.", "case": "nightly", "source_task_id": "t-1"},
                    path=asks_file,
                )
                self.assertIsNone(nid2)
                raw = ask_store.read_raw_asks(asks_file)
                self.assertEqual(len(raw), 1)
                self.assertEqual(ask_store.kind_of(raw[0]), "notice")

                # topics.save_proposal accepts next_action="none" without recommend_title/recommend_brief.
                notice_json = state / "notice.json"
                notice_json.write_text(
                    json.dumps({"next_action": "none", "conclusion": "Docs updated and verified.", "case": "docs"}),
                    encoding="utf-8",
                )
                topics.save_proposal("t-notice-2", notice_json)
                all_items = [ask_store.normalize(x) for x in ask_store.read_raw_asks(asks_file)]
                self.assertEqual(len(all_items), 2)
                self.assertTrue(all(x["kind"] == "notice" for x in all_items))

                # server.decide_ask accepts decision="seen" for notice without delivering to conductor.
                with mock.patch.object(topics, "_deliver_line") as deliver_mock:
                    res = server.decide_ask({"id": nid, "decision": "seen"})
                self.assertTrue(res["ok"])
                deliver_mock.assert_not_called()
                remaining = ask_store.read_raw_asks(asks_file)
                self.assertEqual(len(remaining), 1)
                self.assertNotEqual(remaining[0]["id"], nid)

    def test_remind_ui_keeps_notices_separate_without_yes_no_and_matches_badge(self):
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

deck.rooms = [];
deck.asks = [
  {{ id: 'ask-1', kind: 'ask', text: 'Deploy build?', case: 'release', from: 'conductor', room: 'conductor', asked_at: '2026-12-25T05:00:00Z' }},
  {{ id: 'ask-2', kind: 'proposal', text: 'Refactored tests.', recommend: 'Merge PR next', case: 'ci', from: 'conductor', room: 'conductor', asked_at: '2026-12-25T05:05:00Z' }},
  {{ id: 'ask-3', kind: 'notice', text: 'Nightly index finished.', case: 'ops', from: 'conductor', room: 'conductor', asked_at: '2026-12-25T05:10:00Z' }},
];
assert.equal(typeof deck.remindSnapshot, 'function');
const snap = deck.remindSnapshot();
assert.equal(snap.asks.length, 1);
assert.equal(snap.proposals.length, 1);
assert.equal(snap.notices.length, 1);
assert.equal(snap.total, 3);

deck.renderRemindView();
assert.equal(nodes['remind-badge'].textContent, '3');

// Notices render in their own section with a seen button and NO Yes/No decision buttons.
const noticeCards = nodes['v-remind'].querySelectorAll('.kind-notice');
assert.equal(noticeCards.length, 1);
assert.ok(noticeCards[0].querySelector('.btn-seen'), 'notice card needs a mark-seen button');
assert.equal(noticeCards[0].querySelector('.btn-yes'), null, 'notice card must not have a Yes button');
assert.equal(noticeCards[0].querySelector('.btn-no'), null, 'notice card must not have a No button');

// When only notices remain, badge uses notice-only style (not red alert).
deck.asks = [deck.asks[2]];
deck.renderRemindView();
assert.equal(nodes['remind-badge'].textContent, '1');
assert.equal(nodes['remind-badge'].classList.contains('has-items'), false);
assert.equal(nodes['remind-badge'].classList.contains('notice-only'), true);

// Unanswered ask from a closed/missing worker room (room-1 not in deck.rooms) stays visible in Remind and badge!
deck.rooms = [];
deck.asks = [
  {{ id: 'ask-closed-worker', kind: 'ask', text: 'Continue after restart?', case: 'worker-1', from: 'room-1', room: 'room-1', asked_at: '2026-12-25T05:15:00Z' }},
];
const closedSnap = deck.remindSnapshot();
assert.equal(closedSnap.asks.length, 1, 'ask from closed room-1 must remain visible');
assert.equal(closedSnap.total, 1);
deck.renderRemindView();
assert.equal(nodes['remind-badge'].textContent, '1');
assert.equal(nodes['remind-badge'].classList.contains('has-items'), true);
""")


if __name__ == "__main__":
    unittest.main()
