'use strict';

const WIDE = /[ᄀ-ᅟ⺀-〾ぁ-㏿㐀-䶿一-鿿ꀀ-꓏가-힣豈-﫿︰-﹏＀-｠￠-￦\u{1F300}-\u{1F64F}\u{1F900}-\u{1F9FF}\u{20000}-\u{3FFFD}]/u;
const ESC = /\x1b\[([0-9;:?<>=]*)[ -/]*([@-~])|\x1b\]([\s\S]*?)(?:\x07|\x1b\\)|\x1b[P^_][\s\S]*?\x1b\\|\x1b[@-Z\\-_]|[\x00-\x08\x0b-\x1f\x7f]/g;
const URL_RE = /https?:\/\/[^\s"'<>`\u3000-\u303f\uff00-\uffef]+/g;
const URL_END_PUNCT_RE = /[。、．，）」』】〉》〕］｝・：；！？,;:!?]$/;
const BASE = { fg: null, bg: null, bold: false, dim: false, italic: false, underline: false, inverse: false, oscUrl: null };

function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
}

function cellWidth(ch) { return WIDE.test(ch) ? 2 : 1; }

function trimUrlEnd(raw) {
  let s = raw;
  while (s.length > 8) {
    if (URL_END_PUNCT_RE.test(s) || s.endsWith('.')) { s = s.slice(0, -1); continue; }
    const last = s[s.length - 1];
    if (last === ')' && (s.split('(').length - 1) < (s.split(')').length - 1)) { s = s.slice(0, -1); continue; }
    if (last === ']' && (s.split('[').length - 1) < (s.split(']').length - 1)) { s = s.slice(0, -1); continue; }
    if (last === '}' && (s.split('{').length - 1) < (s.split('}').length - 1)) { s = s.slice(0, -1); continue; }
    break;
  }
  return s;
}

const AGY_256_FG = {
  111: 'var(--c4)',
  114: 'var(--c2)',
  146: 'var(--muted)',
  189: 'var(--fg)',
  221: 'var(--c3)',
  238: 'var(--line)',
};
const AGY_256_BG = {
  236: 'var(--frame)',
};

function color256(n, isBg = false, agy = false) {
  if (n < 16) return `var(--c${n})`;
  if (agy) {
    if (isBg && AGY_256_BG[n]) return AGY_256_BG[n];
    if (!isBg && AGY_256_FG[n]) return AGY_256_FG[n];
    if (n >= 232) {
      if (isBg) return n <= 239 ? 'var(--frame)' : 'var(--c8bg, var(--frame))';
      if (n <= 239) return 'var(--line)';
      if (n <= 247) return 'var(--muted)';
      return 'var(--fg)';
    }
  }
  if (n < 232) { n -= 16; const s = [0, 95, 135, 175, 215, 255]; return `rgb(${s[Math.floor(n / 36)]},${s[Math.floor(n / 6) % 6]},${s[n % 6]})`; }
  const g = 8 + (n - 232) * 10;
  return `rgb(${g},${g},${g})`;
}

function applySgr(st, params, agy = false) {
  const groups = params === '' ? ['0'] : params.split(';');
  for (let i = 0; i < groups.length; i++) {
    const sub = groups[i].split(':').map(x => (x === '' ? null : Number(x)));
    const c = sub[0] ?? 0;
    if (c === 38 || c === 48) {
      const isBg = c === 48;
      let col = null;
      if (sub.length > 1) {
        if (sub[1] === 5) col = color256(sub[2] ?? 0, isBg, agy);
        else if (sub[1] === 2) col = `rgb(${(sub.length >= 6 ? sub.slice(3, 6) : sub.slice(2, 5)).map(v => v ?? 0).join(',')})`;
      } else if (Number(groups[i + 1]) === 5) {
        col = color256(Number(groups[i + 2]) || 0, isBg, agy); i += 2;
      } else if (Number(groups[i + 1]) === 2) {
        col = `rgb(${[groups[i + 2], groups[i + 3], groups[i + 4]].map(v => Number(v) || 0).join(',')})`; i += 4;
      }
      if (col === 'var(--c8)' && isBg) col = 'var(--c8bg, var(--c8))';
      if (col) st[isBg ? 'bg' : 'fg'] = col;
    } else if (c === 0) { const keepOsc = st.oscUrl; Object.assign(st, BASE); st.oscUrl = keepOsc; }
    else if (c === 1) st.bold = true;
    else if (c === 2) st.dim = true;
    else if (c === 3) st.italic = true;
    else if (c === 4) st.underline = true;
    else if (c === 7) st.inverse = true;
    else if (c === 22) { st.bold = false; st.dim = false; }
    else if (c === 23) st.italic = false;
    else if (c === 24) st.underline = false;
    else if (c === 27) st.inverse = false;
    else if (c >= 30 && c <= 37) st.fg = `var(--c${c - 30})`;
    else if (c === 39) st.fg = null;
    else if (c >= 40 && c <= 47) st.bg = `var(--c${c - 40})`;
    else if (c === 49) st.bg = null;
    else if (c >= 90 && c <= 97) st.fg = `var(--c${c - 82})`;
    else if (c === 100) st.bg = 'var(--c8bg, var(--c8))';
    else if (c >= 101 && c <= 107) st.bg = `var(--c${c - 92})`;
  }
}

// tmux carries attributes across lines in capture-pane -e output, so st flows from one line to the next.
function parseLine(raw, st, agy = false) {
  const segs = [];
  let last = 0, m;
  ESC.lastIndex = 0;
  const push = text => { if (text) segs.push({ text, st: { ...st } }); };
  while ((m = ESC.exec(raw))) {
    push(raw.slice(last, m.index));
    if (m[2] === 'm' && m[1] !== undefined && !/[?<>=]/.test(m[1])) applySgr(st, m[1], agy);
    else if (m[3] !== undefined && m[3].startsWith('8;')) {
      const sep = m[3].indexOf(';', 2);
      if (sep >= 0) {
        const u = m[3].slice(sep + 1);
        st.oscUrl = /^https?:\/\/[^\s"'<>`]+$/.test(u) ? u : null;
      }
    }
    last = ESC.lastIndex;
  }
  push(raw.slice(last));
  return segs;
}

function appendText(parent, text) {
  let run = '', wide = false;
  const flush = () => {
    if (!run) return;
    if (wide) parent.appendChild(el('span', 'w', run));
    else parent.appendChild(document.createTextNode(run));
    run = '';
  };
  for (const ch of text) {
    const w = WIDE.test(ch);
    if (run && w !== wide) flush();
    run += ch; wide = w;
  }
  flush();
}

function isAgyUserSegs(segs, inBlock) {
  if (!segs.length) return false;
  const isBandStyle = st => st.bold && (st.fg === 'var(--c4)' || st.fg === 'var(--c12)' || st.fg === 'rgb(135,175,255)') && !st.bg && !st.inverse;
  const nonWs = segs.filter(s => s.text.trim().length > 0);
  if (nonWs.length ? !nonWs.every(s => isBandStyle(s.st)) : !isBandStyle(segs[0].st)) return false;
  const plain = segs.map(s => s.text).join('');
  if (plain.startsWith('> ')) return true;
  return inBlock && plain.startsWith('  ');
}

function renderLine(line, segs, agyUser = false) {
  line.textContent = '';
  line.classList.toggle('agy-user', agyUser);
  if (agyUser) {
    const text = segs.map(s => s.text).join('');
    if (text.startsWith('> ')) {
      line.appendChild(el('span', 'agy-caret', '>'));
      appendText(line, text.slice(1));
    } else {
      appendText(line, text);
    }
    linkify(line);
    return;
  }
  for (const s of segs) {
    let fg = s.st.fg, bg = s.st.bg;
    if (s.st.inverse) [fg, bg] = [bg || 'var(--bg)', fg || 'var(--fg)'];
    if (!s.st.oscUrl && !fg && !bg && !s.st.bold && !s.st.dim && !s.st.italic && !s.st.underline) { appendText(line, s.text); continue; }
    const node = s.st.oscUrl ? el('a', bg ? 'u b' : 'u') : el('span', bg ? 'b' : '');
    if (s.st.oscUrl) {
      node.dataset.oscUrl = s.st.oscUrl;
      node.dataset.url = s.st.oscUrl;
      node.href = s.st.oscUrl;
      node.target = '_blank';
      node.rel = 'noopener';
    }
    if (fg) node.style.color = fg;
    if (bg) node.style.background = bg;
    if (s.st.bold) node.style.fontWeight = 'bold';
    if (s.st.dim) node.style.opacity = 'var(--dim, .6)';
    if (s.st.italic) node.style.fontStyle = 'italic';
    if (s.st.underline) node.style.textDecoration = 'underline';
    appendText(node, s.text);
    line.appendChild(node);
  }
  linkify(line);
}

function renderParsedLines(rawLines, { agy = false, agyLimit = rawLines.length, keys = null, startIndex = 0, getLine }) {
  let inAgyUser = false;
  let dirty = false;
  const st = { ...BASE };
  rawLines.forEach((raw, i) => {
    const startSt = keys && i >= startIndex ? JSON.stringify(st) : '';
    const segs = parseLine(raw ?? '', st, agy);
    inAgyUser = agy && i < agyLimit && isAgyUserSegs(segs, inAgyUser);
    if (i < startIndex) return;
    if (keys) {
      const key = startSt + '\u0000' + (inAgyUser ? '1' : '0') + '\u0000' + raw;
      if (keys[i] === key) return;
      keys[i] = key;
    }
    dirty = true;
    renderLine(getLine(i), segs, inAgyUser);
  });
  return dirty;
}

function linkify(line) {
  const walker = document.createTreeWalker(line, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walker.nextNode()) {
    const tn = walker.currentNode;
    if (!tn.data.includes('http')) continue;
    if (tn.parentElement && typeof tn.parentElement.closest === 'function' && tn.parentElement.closest('a.u')) continue;
    nodes.push(tn);
  }
  for (const node of nodes) {
    const parts = [];
    let last = 0, m;
    URL_RE.lastIndex = 0;
    while ((m = URL_RE.exec(node.data))) {
      parts.push(document.createTextNode(node.data.slice(last, m.index)));
      const url = trimUrlEnd(m[0]);
      const a = el('a', 'u', url);
      a.dataset.url = url;
      a.href = url;
      a.target = '_blank';
      a.rel = 'noopener';
      parts.push(a);
      if (url.length < m[0].length) {
        parts.push(document.createTextNode(m[0].slice(url.length)));
      }
      last = URL_RE.lastIndex;
    }
    if (!parts.length) continue;
    parts.push(document.createTextNode(node.data.slice(last)));
    node.replaceWith(...parts);
  }
}

function parseCalendarDay(raw) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(raw || '').trim());
  if (!m) return null;
  const y = Number(m[1]), mo = Number(m[2]), d = Number(m[3]);
  const dt = new Date(y, mo - 1, d);
  if (dt.getFullYear() !== y || dt.getMonth() !== mo - 1 || dt.getDate() !== d) return null;
  return dt;
}

function isJaBrowser() {
  try {
    const lang = (typeof navigator !== 'undefined' && navigator.language) || '';
    return lang.toLowerCase().startsWith('ja');
  } catch {
    return false;
  }
}

function formatDateYMD(input, { isCalendar = false } = {}) {
  if (!input) return '';
  const dt = isCalendar ? parseCalendarDay(input) : (input instanceof Date ? input : new Date(input));
  if (!dt || Number.isNaN(dt.getTime())) return String(input);
  const y = String(dt.getFullYear()).padStart(4, '0');
  const m = String(dt.getMonth() + 1).padStart(2, '0');
  const d = String(dt.getDate()).padStart(2, '0');
  if (isJaBrowser() && typeof Intl !== 'undefined' && Intl.DateTimeFormat) {
    try {
      const fmt = new Intl.DateTimeFormat('ja-JP', { year: 'numeric', month: '2-digit', day: '2-digit' });
      return fmt.formatToParts(dt).map(p => {
        if (p.type === 'year') return y;
        if (p.type === 'month') return m;
        if (p.type === 'day') return d;
        return p.value;
      }).join('');
    } catch { /* fallback to ISO */ }
  }
  return `${y}-${m}-${d}`;
}

globalThis.RoomDisplay = Object.assign(globalThis.RoomDisplay || {}, {
  parseCalendarDay,
  formatDateYMD,
});
