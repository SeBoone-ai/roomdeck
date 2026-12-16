"""Regression tests for compact Local CPU/Mem/Disk machine status icons."""

import shutil
import subprocess
from pathlib import Path

import pytest

REPO_DIR = Path(__file__).resolve().parents[1]
STATIC_DIR = REPO_DIR / "roomdeck" / "static"


def test_load_section_hidden_and_machine_header_styles_present():
    index_html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    deck_css = (STATIC_DIR / "deck.css").read_text(encoding="utf-8")
    deck_js = (STATIC_DIR / "deck.js").read_text(encoding="utf-8")

    assert '<section id="load-sec" class="sec" hidden><div id="load"></div></section>' in index_html
    assert '<div class="sec-title">MACHINE</div>' not in index_html

    for selector in (
        ".grp.machine-hdr",
        ".machine-metrics",
        ".machine-metric",
        ".machine-metric.warn",
        ".machine-ico",
    ):
        assert selector in deck_css

    for icon_key in ("cpu:", "mem:", "disk:"):
        assert icon_key in deck_js
    assert "function buildLocalMetrics(" in deck_js
    assert "local-machine-hdr" in deck_js


def test_local_machine_metrics_render_and_warn_states():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")

    script = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

class El {
  constructor(tag, cls = '') {
    this.tagName = tag.toUpperCase();
    this.className = cls;
    this.children = [];
    this.dataset = {};
    this._attrs = {};
    this.title = '';
    this.textContent = '';
    this.innerHTML = '';
    this.hidden = false;
    this.style = { setProperty() {}, removeProperty() {} };
    this.classList = { add() {}, remove() {}, toggle() {}, contains: (c) => this.className.split(/\s+/).includes(c) };
  }
  appendChild(c) { this.children.push(c); return c; }
  append(...nodes) { for (const n of nodes) this.appendChild(n); }
  setAttribute(k, v) { this._attrs[k] = String(v); }
  getAttribute(k) { return this._attrs[k] ?? null; }
  querySelector() { return null; }
  querySelectorAll() { return []; }
  addEventListener() {}
}

const byId = {
  'load': new El('div'),
  'load-sec': new El('section'),
  'local-machine-hdr': new El('div', 'grp machine-hdr local-hdr'),
};

const src = fs.readFileSync(process.argv[1], 'utf8');
const iconsBlock = src.slice(src.indexOf('const ICONS = {'), src.indexOf('const RENAME ='));
const machineBlock = src.slice(
  src.indexOf('function renderLoad(d)'),
  src.indexOf('document.addEventListener(\'keydown\''),
);
const elHelper = 'function el(tag, cls, text) { const e = new El(tag, cls); if (text !== undefined) e.textContent = text; return e; }';

const ctx = {
  El,
  document: {
    createElement: (t) => new El(t),
    getElementById: (id) => byId[id] || null,
  },
  deck: { load: null },
};

vm.runInNewContext(`${elHelper}\n${iconsBlock}\n${machineBlock}`, ctx);

const normal = ctx.buildLocalMetrics({ cpu: 14, memory: 39, diskFreeGb: 912 });
assert.equal(normal.className, 'machine-metrics');
assert.equal(normal.children.length, 3);
assert.deepEqual(
  normal.children.map((c) => c.children[1].textContent),
  ['14%', '39%', '912GB'],
);
assert.deepEqual(
  normal.children.map((c) => c.title),
  ['CPU: 14%', 'Mem: 39%', 'Disk: 912GB free'],
);
assert.deepEqual(
  normal.children.map((c) => c.getAttribute('aria-label')),
  ['CPU: 14%', 'Mem: 39%', 'Disk: 912GB free'],
);
assert.ok(normal.children.every((c) => !c.className.includes('warn')));
assert.ok(normal.children.every((c) => c.children[0].innerHTML.includes('<svg ')));

const warned = ctx.buildLocalMetrics({ cpu: 92, memory: 88, diskFreeGb: 45 });
assert.ok(warned.children.every((c) => c.className.includes('warn')));

const empty = ctx.buildLocalMetrics(null);
assert.deepEqual(
  empty.children.map((c) => c.children[1].textContent),
  ['—', '—', '—'],
);
assert.ok(empty.children.every((c) => !c.className.includes('warn')));

ctx.renderLoad({ cpu: 21, memory: 50, diskFreeGb: 120 });
assert.equal(byId['load-sec'].hidden, true);
assert.equal(byId['load'].textContent, '');
assert.equal(byId['local-machine-hdr'].children[0].textContent, 'Local');
assert.equal(byId['local-machine-hdr'].children[1].className, 'machine-metrics');
"""
    res = subprocess.run(
        [node, "-e", script, str(STATIC_DIR / "deck.js")],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert res.returncode == 0, f"stdout:\n{res.stdout}\nstderr:\n{res.stderr}"
