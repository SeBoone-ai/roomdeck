"""Unit and static tests for composer P1 guards: secret paste detection, prompt history, and >32 KiB paste attachment."""

from __future__ import annotations

import json
import pathlib
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
CHAT_JS = ROOT / "roomdeck" / "static" / "chat.js"
CSS_FILE = ROOT / "roomdeck" / "static" / "room-shared.css"
INDEX_HTML = ROOT / "roomdeck" / "static" / "index.html"


def _run_node(script: str) -> dict:
    res = subprocess.run(
        ["node", "-e", script],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if res.returncode != 0:
        raise AssertionError(f"node failed ({res.returncode}):\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}")
    return json.loads(res.stdout)


def _load_helpers_preamble() -> str:
    return f"""
const fs = require('fs');
const vm = require('vm');
const code = fs.readFileSync({json.dumps(str(CHAT_JS))}, 'utf8');
const store = new Map();
const sandbox = {{
  console,
  TextEncoder,
  Date,
  Math,
  JSON,
  Set,
  Map,
  RegExp,
  Array,
  Object,
  String,
  Boolean,
  Number,
  localStorage: {{
    getItem: k => store.has(k) ? store.get(k) : null,
    setItem: (k, v) => store.set(k, String(v)),
    removeItem: k => store.delete(k),
  }},
  document: {{
    createElement: () => ({{
      className: '', textContent: '', hidden: false, style: {{}}, dataset: {{}},
      setAttribute() {{}}, append() {{}}, appendChild() {{}}, addEventListener() {{}},
      querySelector() {{ return null; }}, querySelectorAll() {{ return []; }},
      replaceChildren() {{}}, focus() {{}}, removeAttribute() {{}},
    }}),
    createElementNS: () => ({{ setAttribute() {{}}, append() {{}} }}),
    createTextNode: t => ({{ textContent: t }}),
    addEventListener() {{}},
    body: {{ append() {{}} }},
  }},
  window: {{}},
  setTimeout: () => 0,
  clearTimeout: () => {{}},
  fetch: async () => ({{ ok: true, json: async () => ({{}}) }}),
  chatDiv: () => ({{ className: '', textContent: '', hidden: false, style: {{}}, dataset: {{}}, setAttribute() {{}}, append() {{}}, addEventListener() {{}}, replaceChildren() {{}} }}),
  chatButton: () => ({{ className: '', textContent: '', hidden: false, style: {{}}, dataset: {{}}, setAttribute() {{}}, append() {{}}, addEventListener() {{}} }}),
  chatIcon: () => ({{}}),
  isMobile: () => false,
  formatModelLabel: m => m,
}};
vm.createContext(sandbox);
vm.runInContext(code, sandbox);
const ctxEval = expr => vm.runInContext(expr, sandbox);
"""


class ComposerP1Tests(unittest.TestCase):
    def test_detect_and_redact_secrets(self):
        # Build synthetic test tokens dynamically so static leak scanners do not flag test literals.
        script = _load_helpers_preamble() + r"""
const samples = {
  openai: 'sk-' + 'proj-' + 'A1b2C3d4E5f6G7h8I9j0K1l2M3n4',
  anthropic: 'sk-' + 'ant-' + 'api03-' + 'a1b2c3d4e5f6g7h8i9j0k1l2',
  github_classic: 'ghp' + '_' + 'A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8',
  github_pat: 'github_' + 'pat_' + '11ABCDEFG0_a1b2c3d4e5f6g7h8i9j0k1l2m3n4',
  aws: 'AK' + 'IA' + 'IOSFODNN7EXAMPLE',
  slack: 'xox' + 'b-' + '1234567890-1234567890-abcdef',
  google: 'AI' + 'za' + 'SyA1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q',
  pem: '-----BEGIN RSA ' + 'PRIVATE KEY-----\nMIIEowIBAAKCAQEA\n-----END RSA ' + 'PRIVATE KEY-----',
  benign: 'Please review roomdeck/static/chat.js and summarize the changes.',
};
const detected = {};
const redacted = {};
for (const [k, v] of Object.entries(samples)) {
  detected[k] = sandbox.detectSecrets(v);
  redacted[k] = sandbox.redactSecrets(v);
}
console.log(JSON.stringify({ detected, redacted }));
"""
        out = _run_node(script)
        det = out["detected"]
        red = out["redacted"]
        for key in ("openai", "anthropic", "github_classic", "github_pat", "aws", "slack", "google", "pem"):
            self.assertTrue(len(det[key]) >= 1, f"expected secret detected for {key}, got {det[key]}")
            self.assertIn("REDACTED", red[key], f"expected redaction for {key}, got {red[key]}")
        self.assertEqual(det["benign"], [])
        self.assertEqual(red["benign"], "Please review roomdeck/static/chat.js and summarize the changes.")

    def test_prompt_history_bounds_and_never_stores_secrets(self):
        script = _load_helpers_preamble() + r"""
const ph = ctxEval('PromptHistory');
const room = 'room-1';
ph.push(room, '   ');
ph.push(room, 'first prompt');
ph.push(room, 'first prompt'); // consecutive duplicate skipped
ph.push(room, 'second prompt');
// Even if caller passes text directly, secrets MUST never be stored.
const secretMsg = 'token is ' + 'ghp' + '_' + 'A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8';
ph.push(room, secretMsg);
const afterSecret = ph.load(room);
for (let i = 0; i < 60; i++) ph.push(room, 'msg ' + i);
const bounded = ph.load(room);
console.log(JSON.stringify({ afterSecret, boundedLen: bounded.length, boundedFirst: bounded[0], boundedLast: bounded[bounded.length - 1], limit: ctxEval('PROMPT_HISTORY_LIMIT') }));
"""
        out = _run_node(script)
        self.assertEqual(out["afterSecret"], ["first prompt", "second prompt"])
        self.assertEqual(out["boundedLen"], out["limit"])
        self.assertEqual(out["limit"], 50)
        self.assertEqual(out["boundedLast"], "msg 59")
        self.assertEqual(out["boundedFirst"], "msg 10")

    def test_large_paste_threshold_and_chat_js_wires_features(self):
        script = _load_helpers_preamble() + r"""
console.log(JSON.stringify({
  largeBytes: ctxEval('LARGE_PASTE_BYTES'),
  asciiLen: sandbox.utf8ByteLength('a'.repeat(32769)),
  utf8Len: sandbox.utf8ByteLength('\u00e9'.repeat(20000)),
}));
"""
        out = _run_node(script)
        self.assertEqual(out["largeBytes"], 32768)
        self.assertEqual(out["asciiLen"], 32769)
        self.assertEqual(out["utf8Len"], 40000)

        src = CHAT_JS.read_text(encoding="utf-8")
        self.assertIn("this.secretWarn", src)
        self.assertIn("this._secretTainted", src)
        self.assertIn("attachLargePaste", src)
        self.assertIn("PromptHistory.push", src)
        self.assertIn("this._historyIdx", src)

    def test_secret_tainted_submit_never_persisted_in_history(self):
        script = _load_helpers_preamble() + r"""
const ph = ctxEval('PromptHistory');
const ChatView = ctxEval('ChatView');
const submitted = [];
const uploaded = [];
const listeners = {};
function makeEl() {
  const el = {
    className: '', textContent: '', value: '', hidden: false, disabled: false,
    style: {}, dataset: {}, selectionStart: 0, selectionEnd: 0,
    setAttribute() {}, append() {}, appendChild() {}, replaceChildren() {},
    addEventListener(type, fn) { (listeners[type] = listeners[type] || []).push(fn); },
    querySelector() { return null; }, querySelectorAll() { return []; },
    focus() {}, removeAttribute() {}, setSelectionRange(a, b) { el.selectionStart = a; el.selectionEnd = b; },
    requestSubmit() { view.submit(); },
  };
  return el;
}
sandbox.document.createElement = makeEl;
sandbox.chatDiv = makeEl;
sandbox.chatButton = makeEl;
sandbox.File = class File { constructor(parts, name, opts) { this.parts = parts; this.name = name; this.type = opts?.type || ''; this.size = parts.join('').length; } };
const pane = {
  submitChat: async t => { submitted.push(t); return true; },
  uploadDroppedFiles: async files => { uploaded.push(...files.map(f => ({ name: f.name, size: f.size }))); return ['/tmp/pasted.txt']; },
  hasForeignFocus: () => true,
  toast() {},
};
const view = new ChatView(pane);
view.room = 'room-test';
view.autosize = () => {};
view.scrollToEnd = () => {};
view.syncThinkingIndicator = () => {};
view.hideSlashMenu = () => {};
view.hideComposerPopup = () => {};
view.updateSlashMenu = () => {};

(async () => {
  // 1. Secret paste -> Proceed -> Send must NOT enter history.
  const secret = 'sk-' + 'proj-' + 'A1b2C3d4E5f6G7h8I9j0K1l2M3n4';
  const pasteEv = {
    clipboardData: { items: [], getData: k => k === 'text/plain' ? secret : '' },
    preventDefault() { this.prevented = true; },
    prevented: false,
  };
  for (const fn of listeners.paste || []) fn(pasteEv);
  const warnedOnSecret = !view.secretWarn.hidden && pasteEv.prevented;
  await view.resolveSecretGuard('proceed');
  await view.submit();
  // 2. Normal submit SHOULD enter history.
  view.input.value = 'normal message one';
  await view.submit();
  view.input.value = 'normal message two';
  await view.submit();
  // 3. Large paste (>32 KiB) auto-attaches as .txt file.
  const big = 'x'.repeat(32769);
  const bigEv = {
    clipboardData: { items: [], getData: k => k === 'text/plain' ? big : '' },
    preventDefault() { this.prevented = true; },
    prevented: false,
  };
  for (const fn of listeners.paste || []) fn(bigEv);
  await new Promise(r => setTimeout(r, 10));
  const history = ph.load('room-test');
  console.log(JSON.stringify({ warnedOnSecret, submitted, history, bigPrevented: bigEv.prevented, uploaded }));
})();
"""
        out = _run_node(script)
        self.assertTrue(out["warnedOnSecret"])
        self.assertEqual(len(out["submitted"]), 3)
        self.assertEqual(out["history"], ["normal message one", "normal message two"])
        self.assertTrue(out["bigPrevented"])
        self.assertEqual(len(out["uploaded"]), 1)
        self.assertTrue(out["uploaded"][0]["name"].endswith(".txt"))

    def test_styles_and_cache_busters(self):
        css = CSS_FILE.read_text(encoding="utf-8")
        self.assertIn(".secret-warn", css)
        html = INDEX_HTML.read_text(encoding="utf-8")
        self.assertNotIn('src="static/chat.js?v=3"', html)


if __name__ == "__main__":
    unittest.main()
