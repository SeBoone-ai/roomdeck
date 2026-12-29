'use strict';

const KEYMAP = { Escape: 'Escape', Backspace: 'BSpace', Delete: 'DC', ArrowUp: 'Up', ArrowDown: 'Down', ArrowLeft: 'Left',
  ArrowRight: 'Right', Home: 'Home', End: 'End', PageUp: 'PageUp', PageDown: 'PageDown' };
const CLIENT_LABELS = { claude: 'Claude', codex: 'GPT', agy: 'Antigravity', grok: 'Grok', shell: 'Shell' };
function roomDisplayName(name) {
  return name === 'main' ? 'Talk' : name;
}

function roomDetail(name, label) {
  if (roomDisplayName(name) === 'Talk' && [name, 'Talk'].includes(label)) return '';
  return label || '';
}

const isPersonalWorkRoom = name => /^room-[1-9][0-9]?$/.test(name);
const COMMAND_TEXT = { progress: 'Status update?', compact: '/compact', wrapup: 'Wrap up this session' };
const THREAD_STATUS_LABELS = { waiting: 'Waiting', acked: 'In progress', handed: 'Handed off', answered: 'Answered', noted: 'Noted', quarantined: 'Invalid' };
const threadStatusLabel = t => t?.status_label || THREAD_STATUS_LABELS[t?.status] || t?.status || '';
const ICONS = {
  headphones: '<path d="M3 14h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-7a9 9 0 0 1 18 0v7a2 2 0 0 1-2 2h-1a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h3"/>',
  progress: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/><path d="M9.5 8.2a2.5 2.5 0 0 1 5 .8c0 1.5-2.5 2.1-2.5 2.1"/><path d="M12 14.2h.01"/>',
  compress: '<path d="M4 14h6v6M20 10h-6V4M14 10l7-7M3 21l7-7"/>',
  moon: '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z" fill="currentColor" stroke="none"/>',
  dpad: '<path d="M12 3v18M3 12h18M9 6l3-3 3 3M9 18l3 3 3-3M6 9l-3 3 3 3M18 9l3 3-3 3"/>',
  play: '<polygon points="6 4 20 12 6 20 6 4" fill="currentColor" stroke="none"/>',
  check: '<polyline points="20 6 9 17 4 12"/>',
  close: '<line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>',
  consult: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
  eyeOff: '<path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94"/><line x1="1" y1="1" x2="23" y2="23"/>',
  plus: '<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>',
  skipNext: '<polygon points="5 4 15 12 5 20 5 4"/><line x1="19" y1="5" x2="19" y2="19"/>',
  pause: '<rect x="6" y="4" width="4" height="16"/><rect x="14" y="4" width="4" height="16"/>',
  chat: '<path d="M4 5h16v11H9l-5 4z"/>',
  term: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 9l3 3-3 3M13 15h4"/>',
  browser: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a13 13 0 0 1 0 18M12 3a13 13 0 0 0 0 18"/>',
  star: '<polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>',
  chevronRight: '<polyline points="9 6 15 12 9 18"/>',
  chevronDown: '<polyline points="6 9 12 15 18 9"/>',
  down: '<path d="M12 5v14M6 13l6 6 6-6"/>',
  power: '<path d="M12 3v9M18.4 6.6a9 9 0 1 1-12.8 0"/>',
  rooms: '<rect x="8" y="8" width="13" height="12" rx="1.5"/><path d="M16 4H4.5A1.5 1.5 0 0 0 3 5.5V15"/>',
  alert: '<circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5"/><path d="M12 16.5h.01"/>',
  splitUp: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 12h18M12 7l-2 2M12 7l2 2"/>',
  splitDown: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 12h18M12 17l-2-2M12 17l2-2"/>',
  splitLeft: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M12 3v18M7 12l2-2M7 12l2 2"/>',
  splitRight: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M12 3v18M17 12l-2-2M17 12l-2 2"/>',
  cpu: '<rect x="7" y="7" width="10" height="10" rx="1"/><path d="M9 3v4M15 3v4M9 17v4M15 17v4M3 9h4M3 15h4M17 9h4M17 15h4"/>',
  mem: '<rect x="3" y="6" width="18" height="10" rx="1.5"/><path d="M7 16v3M12 16v3M17 16v3M7 10h2M11 10h2M15 10h2"/>',
  disk: '<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v12c0 1.66 3.58 3 8 3s8-1.34 8-3V6"/><path d="M4 12c0 1.66 3.58 3 8 3s8-1.34 8-3"/>',
};
function svgIcon(paths, cls = 'ui-svg') {
  const wrap = el('span', cls);
  wrap.innerHTML = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;
  return wrap;
}
function iconButton(paths, title, ariaLabel = title, cls = 'icon-btn') {
  const b = el('button', cls);
  b.type = 'button';
  b.title = title;
  b.setAttribute('aria-label', ariaLabel);
  b.innerHTML = `<svg class="ico" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;
  return b;
}
const RENAME = '__rename';
const MENU_OPTION = '__menu';
const SIDE_TABS = ['room', 'remind'];
const ASK_DECISION_TOASTS = {
  yes: 'Sent "Yes"',
  no: 'Sent "No"',
  approve_rec: 'Proceeding with recommended option',
  seen: 'Marked as seen',
};
const STATE_LABELS = { working: 'Working', input: 'Input', approval: 'Approval', standby: 'Idle', ended: 'Ended', unknown: 'Unknown' };
const STATE_BADGE_TEXT = { working: 'Working', input: 'Idle', approval: 'Approval', standby: 'Idle', ended: 'Ended', unknown: 'Unknown' };
const STATE_BADGE_CLASS = { working: 'is-working', input: 'is-idle', approval: 'is-approval', standby: 'is-idle', ended: 'is-exited', unknown: 'is-error' };
const STATUS_ICONS = {
  working: '<path d="M12 3a9 9 0 1 0 9 9"/>',
  approval: '<circle cx="12" cy="12" r="9"/><path d="M12 8v5"/><circle cx="12" cy="16.5" r=".6" fill="currentColor"/>',
  waiting: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  unknown: '<path d="M10.3 4.3L2.6 18a2 2 0 0 0 1.7 3h15.4a2 2 0 0 0 1.7-3L13.7 4.3a2 2 0 0 0-3.4 0z"/><path d="M12 9v4"/><circle cx="12" cy="16.5" r=".6" fill="currentColor"/>',
  ended: '<circle cx="12" cy="12" r="8"/><path d="M9.5 9.5l5 5"/>',
  input: '<circle cx="12" cy="12" r="5"/>',
  standby: '<circle cx="12" cy="12" r="5"/>',
  idle: '<circle cx="12" cy="12" r="5"/>',
  active: '<circle cx="12" cy="12" r="5" fill="currentColor"/>',
};
function setStatusIcon(target, statusKey, tooltip) {
  if (!target) return;
  const key = STATUS_ICONS[statusKey] ? statusKey : 'idle';
  target.dataset.status = statusKey || '';
  if (tooltip) {
    target.title = tooltip;
    target.setAttribute?.('aria-label', tooltip);
  } else {
    target.title = '';
    target.removeAttribute?.('title');
    target.removeAttribute?.('aria-label');
  }
  if (target.dataset.statusIcon !== key) {
    target.dataset.statusIcon = key;
    target.innerHTML = `<svg class="status-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${STATUS_ICONS[key]}</svg>`;
  }
}
const REPORTS = [];
const HISTORY_STEP = 500;
const HISTORY_MAX = 2000;
const NARROW = 700;

const store = {
  get(key, fallback) { try { const v = localStorage.getItem(key); return v === null ? fallback : JSON.parse(v); } catch { return fallback; } },
  set(key, value) { try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* storage unavailable */ } },
};
const slot = new URLSearchParams(location.search).get('w') || '1';
const FS_MIN = 10;
const FS_MAX = 40;
const clampFs = px => Math.max(FS_MIN, Math.min(FS_MAX, Math.round(px)));
const SIDE_FS_MIN = 10;
const SIDE_FS_MAX = 22;
const clampSideFs = px => Math.max(SIDE_FS_MIN, Math.min(SIDE_FS_MAX, Math.round(px)));
const FORCE_MOBILE = new URLSearchParams(location.search).get('mobile') === '1';
const narrowQuery = matchMedia(`(max-width: ${NARROW - 1}px)`);
const isMobile = () => FORCE_MOBILE || narrowQuery.matches;
const defaultSideFs = () => (isMobile() ? 14 : 12);
const sideFontKey = () => (isMobile() ? 'side-font:m' : 'side-font');
const baseFs = () => clampFs(isMobile() ? store.get('fsBaseMobile', 15) : store.get('fsBase', 16));
const metricsCtx = (() => { try { return new OffscreenCanvas(1, 1).getContext('2d'); } catch { return null; } })();

function rowHeight(px) {
  const spec = Math.ceil(px * 1.25);
  if (!metricsCtx) return spec;
  metricsCtx.font = `${px}px ${getComputedStyle(document.documentElement).getPropertyValue('--font')}`;
  const m = metricsCtx.measureText('W');
  const natural = m.fontBoundingBoxAscent + m.fontBoundingBoxDescent;
  if (!(natural > 0)) return spec;
  const dpr = devicePixelRatio || 1;
  return Math.max(spec, Math.ceil(natural * dpr) / dpr);
}
const winId = (() => {
  const key = `winid:${slot}`;
  try { const kept = sessionStorage.getItem(key); if (kept) return kept; } catch { /* storage unavailable */ }
  const id = (crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`).replace(/[^A-Za-z0-9-]/g, '');
  try { sessionStorage.setItem(key, id); } catch { /* storage unavailable */ }
  return id;
})();

function bindPointerDrag(target, onStart) {
  target.addEventListener('pointerdown', e => {
    const handlers = onStart(e);
    if (!handlers) return;
    target.setPointerCapture(e.pointerId);
    const move = ev => handlers.move?.(ev);
    const up = ev => {
      target.removeEventListener('pointermove', move);
      target.removeEventListener('pointerup', up);
      handlers.up?.(ev);
    };
    target.addEventListener('pointermove', move);
    target.addEventListener('pointerup', up);
  });
}

const itemRooms = x => (Array.isArray(x.rooms) && x.rooms.length ? x.rooms : (x.room ? [x.room] : []));

async function copyText(text) {
  try {
    if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(text); return true; }
  } catch { /* fall back below */ }
  const area = el('textarea');
  area.value = text;
  area.style.position = 'fixed';
  area.style.opacity = '0';
  document.body.appendChild(area);
  area.select();
  let ok = false;
  try { ok = document.execCommand('copy'); } catch { ok = false; }
  area.remove();
  return ok;
}

function shellEscape(path) { return path.replace(/([ \t'"\\$`!&;|<>()[\]{}*?#~^])/g, '\\$1'); }

async function post(path, body) {
  const res = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.error || `HTTP ${res.status}`);
    err.httpStatus = res.status;
    throw err;
  }
  return data;
}

const outbox = { items: [], busy: false };
function send(pane, kind, value, target = null) {
  const room = target ? target.room : pane.room;
  const sessionRef = target ? target.sessionRef : pane.sessionRef;
  const viewGen = target ? target.viewGen : pane.viewGen;
  if (!room) return Promise.resolve(false);
  return new Promise(resolve => {
    const last = outbox.items[outbox.items.length - 1];
    if (last && !last.started && last.room === room && last.sessionRef === sessionRef && last.kind === kind && kind !== 'submit') {
      if (kind === 'text') last.value += value; else last.value.push(value);
      last.waiters.push(resolve);
    } else {
      outbox.items.push({ pane, room, sessionRef, viewGen, kind, value: (kind === 'text' || kind === 'submit') ? value : [value], waiters: [resolve] });
    }
    pump();
  });
}
async function pump() {
  if (outbox.busy) return;
  outbox.busy = true;
  while (outbox.items.length) {
    const item = outbox.items[0];
    item.started = true;
    let ok = false;
    try {
      const payload = item.kind === 'keys' ? { room: item.room, keys: item.value } : { room: item.room, text: item.value };
      if (item.sessionRef) payload.session_ref = item.sessionRef;
      const rid = item.pane?.deck?.roomId?.(item.room);
      if (rid) payload.id = rid;
      const endpoint = item.kind === 'submit' ? 'api/submit' : (item.kind === 'text' ? 'api/text' : 'api/keys');
      await post(endpoint, payload);
      ok = true;
    } catch (err) {
      if (item.pane.viewGen === item.viewGen && item.pane.room === item.room) {
        item.pane.fail(`Failed to send: ${err.message}`);
      }
    }
    outbox.items.shift();
    for (const resolve of item.waiters) resolve(ok);
  }
  outbox.busy = false;
}

function keyName(e) {
  if (e.isComposing || e.keyCode === 229) return null;
  const k = e.key;
  if (e.ctrlKey && !e.altKey && !e.metaKey && /^[a-zA-Z]$/.test(k)) {
    const lower = k.toLowerCase();
    if (lower === 'v' || e.shiftKey) return null;
    if (lower === 'c' && !window.getSelection().isCollapsed) return null;
    return `C-${lower}`;
  }
  if (e.ctrlKey || e.metaKey) return null;
  if (k === 'Enter') return e.shiftKey || e.altKey ? 'M-Enter' : 'Enter';
  if (k === 'Tab') return e.shiftKey ? 'BTab' : 'Tab';
  if (/^F([1-9]|1[0-2])$/.test(k)) return k;
  return e.altKey ? null : KEYMAP[k] || null;
}

class Pane {
  constructor(deck) {
    this.deck = deck;
    this.room = null;
    this.sessionRef = null;
    this.viewGen = 0;
    this.isMenuPane = false;
    this.wantedMenu = false;
    this.raw = [];
    this.keys = [];
    this.histLines = 0;
    this.histAllFrame = -1;
    this.histPending = null;
    this.histGen = 0;
    this.frameSeq = 0;
    this.menu = null;
    this.lastCursor = [0, 0];
    this.lastShowCursor = false;
    this.size = '';
    this.lastFrameSize = '';
    this.resizeInFlight = false;
    this.reconcileTimer = null;
    this.lastReconcileAt = 0;
    this.lastReconcileKey = '';
    this.node = el('div', 'pane');
    this.tab = el('div', 'tab');
    this.menuBtn = el('button', 'menu', '☰');
    this.stateDot = el('span', 'dot state-dot');
    this.select = el('select', 'room-select');
    this.cwd = el('span', 'cwd');
    this.err = el('span', 'err');
    this.latestBtn = iconButton(ICONS.down, 'Jump to latest', 'Jump to latest', 'icon-btn pane-latest-btn');
    this.latestBtn.hidden = true;
    this.latestBtn.onclick = () => {
      if (this.gk) this.postGk({ type: 'roomdeck-command', command: 'scroll-latest' });
      else if (this.chat && !this.chat.node.hidden) this.chat.scrollToEnd();
      else { this._userScrolledUp = false; this.screen.scrollTop = this.screen.scrollHeight; this.updateLatestBtn(false); }
    };
    this.arrows = [['up', ICONS.splitUp, 'Split up'], ['down', ICONS.splitDown, 'Split down'], ['left', ICONS.splitLeft, 'Split left'], ['right', ICONS.splitRight, 'Split right']].map(([dir, icon, label]) => {
      const b = iconButton(icon, label, label, 'icon-btn split-btn');
      b.onclick = () => this.deck.split(this, dir);
      return b;
    });
    this.gkBrowserBtn = document.createElement('a');
    this.gkBrowserBtn.className = 'cb icon-btn';
    this.gkBrowserBtn.target = '_blank';
    this.gkBrowserBtn.rel = 'noopener';
    this.gkBrowserBtn.title = 'Browser';
    this.gkBrowserBtn.setAttribute('aria-label', 'Browser');
    this.gkBrowserBtn.innerHTML = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS.browser}</svg>`;
    this.gkBrowserBtn.hidden = true;
    this.gkMode = null;
    this.gkCli = '';
    this.gkScrolledUp = false;
    this.cliBadge = el('span', 'cli-pill');
    this.cliBadge.hidden = true;
    this.stateBadge = el('span', 'state-badge');
    this.stateBadge.hidden = true;
    this.smaller = el('button', 'size-btn', '−');
    this.smaller.title = 'Smaller text';
    this.smaller.setAttribute('aria-label', 'Smaller text');
    this.bigger = el('button', 'size-btn', '＋');
    this.bigger.title = 'Larger text';
    this.bigger.setAttribute('aria-label', 'Larger text');
    this.fsVal = el('span', 'fs-val', String(baseFs()));
    this.fsGroup = el('span', 'fs-group');
    this.fsGroup.append(this.smaller, this.fsVal, this.bigger);
    this.hideBtn = iconButton(ICONS.close, 'Hide pane (room keeps running)', 'Hide pane', 'hide-btn');
    this.closeBtn = iconButton(ICONS.power, 'Close session', 'Close session', 'icon-btn close-btn danger');
    const topicSpecs = {
      new: [ICONS.plus, 'New topic (new)', 'New topic'],
      pass: [ICONS.skipNext, 'Pass to conductor (pass)', 'Pass to conductor'],
      pend: [ICONS.pause, 'Hold topic (pend)', 'Hold topic'],
    };
    this.topicButtons = ['new', 'pass', 'pend'].map(action => {
      const [paths, title, aria] = topicSpecs[action];
      const button = iconButton(paths, title, aria, 'icon-btn topic-action');
      button.dataset.action = action;
      button.hidden = true;
      button.onclick = () => this.topicAction(action);
      return button;
    });
    this.navToggleBtn = iconButton(ICONS.dpad, 'Arrow keys');
    this.navToggleBtn.classList.add('nav-toggle');
    this.navKeys = el('span', 'nav-keys');
    this.navKeys.hidden = true;
    for (const [label, key, cls] of [
      ['←', 'Left', ''], ['↑', 'Up', ''], ['↓', 'Down', ''], ['→', 'Right', ''],
      ['Esc', 'Escape', 'esc'], ['⏎', 'Enter', 'enter'],
    ]) {
      const b = el('button', cls ? `nav-key ${cls}` : 'nav-key', label);
      b.dataset.key = b.title = key;
      b.setAttribute('aria-label', key);
      this.navKeys.append(b);
    }
    this.navBackBtn = el('button', 'icon-btn nav-toggle active nav-back', '123');
    this.navBackBtn.title = 'Choices';
    this.navBackBtn.setAttribute('aria-label', 'Choices');
    this.navKeys.append(this.navBackBtn);
    this.bottomBar = typeof createRoomBottomBar === 'function'
      ? createRoomBottomBar({
          extraControls: [...this.topicButtons, this.navToggleBtn, this.navKeys],
          onCompact: () => this.command('compact'),
          onProgress: () => this.command('progress'),
          onWrapup: () => this.command('wrapup'),
        })
      : null;
    if (this.bottomBar) {
      this.answers = this.bottomBar.node;
      this.choices = this.bottomBar.choices;
      this.choiceNumGroup = this.bottomBar.choiceNumGroup;
      this.answersFooterGroup = this.bottomBar.footerGroup;
      this.compactBtn = this.bottomBar.compactBtn;
      this.progressBtn = this.bottomBar.progressBtn;
      this.wrapupBtn = this.bottomBar.wrapupBtn;
      this.answersChatBtn = this.bottomBar.viewBtn;
    } else {
      this.progressBtn = iconButton(ICONS.progress, 'Status update?', 'Status update?', 'icon-btn');
      this.compactBtn = iconButton(ICONS.compress, 'Compact', 'Compact', 'icon-btn');
      this.wrapupBtn = iconButton(ICONS.moon, 'Wrap up session', 'Wrap up session', 'icon-btn wrapup');
      this.answersChatBtn = iconButton(ICONS.chat, 'Switch to chat view', 'Switch to chat view', 'icon-btn answers-chat-btn is-active');
      this.answersFooterGroup = el('span', 'footer-icon-group');
      this.answersFooterGroup.append(this.compactBtn, this.progressBtn, this.wrapupBtn, this.answersChatBtn);
      this.answers = el('div', 'answers pane-footer');
      this.answers.setAttribute('role', 'toolbar');
      this.choices = el('span', 'choices');
      this.choiceNumGroup = el('span', 'choice-num-group');
      for (const word of ['yes', 'no', '', '1', '2', '3', '4', '5']) {
        if (!word) { this.choices.append(this.choiceNumGroup); continue; }
        const label = word === 'yes' ? 'YES' : word === 'no' ? 'No' : word;
        const b = el('button', word === 'yes' || word === 'no' ? 'choice-yn' : 'choice-num', label);
        b.dataset.word = word;
        b.title = word === 'yes' ? 'Yes (Y)' : word === 'no' ? 'No (N)' : word;
        if (word === 'yes' || word === 'no') this.choices.append(b);
        else this.choiceNumGroup.append(b);
      }
      this.answers.append(this.choices, el('span', 'grow'), ...this.topicButtons, this.answersFooterGroup, this.navToggleBtn, this.navKeys);
    }
    this.tabSpacer = el('span', 'tab-spacer');
    this.tab.append(this.latestBtn, this.menuBtn, this.stateDot, this.select, this.cliBadge, this.stateBadge, this.cwd, this.err, this.tabSpacer, this.gkBrowserBtn, this.fsGroup, ...this.arrows, this.hideBtn, this.closeBtn);
    this.screen = el('div', 'screen');
    this.hist = el('div', 'hist');
    this.live = el('div', 'live');
    this.cursor = el('div', 'cur');
    this.ime = el('textarea', 'ime');
    this.ime.setAttribute('autocapitalize', 'off');
    this.ime.setAttribute('autocomplete', 'off');
    this.ime.setAttribute('spellcheck', 'false');
    this.measure = el('span', 'measure', 'MMMMMMMMMM');
    this.chooser = el('div', 'chooser');
    this.menuSlot = el('div', 'menu-slot');
    this.menuSlot.hidden = true;
    this.toastEl = el('div', 'toast');
    this.toastEl.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';
    this.toastEl.setAttribute('aria-label', 'Copied');
    this.answers.hidden = true;
    this.chat = typeof ChatView !== 'undefined' ? new ChatView(this) : null;
    this.pickerPending = null;
    this.returnChatBar = el('div', 'picker-return-bar');
    this.returnChatBar.hidden = true;
    const returnText = el('span', 'picker-return-text', 'Using terminal picker');
    const returnBtn = iconButton(ICONS.chat, 'Back to chat', 'Back to chat', 'icon-btn picker-return-btn');
    returnBtn.type = 'button';
    returnBtn.onclick = () => { this.pickerPending = null; this.setChatPref('chat'); };
    this.returnChatBar.append(returnText, returnBtn);
    this.screen.append(this.hist, this.live, this.cursor, this.ime, this.measure);
    this.node.append(this.tab, this.screen, this.returnChatBar, ...(this.chat ? [this.chat.node] : []), this.answers, this.chooser, this.menuSlot, this.toastEl);
    this.screen.hidden = true;
    this._userScrolledUp = false;
    this._lastScreenScrollTop = 0;
    this._suppressScreenScroll = false;
    this.bind();
  }

  bind() {
    this.bindToolbar();
    this.bindDrop();
    this.bindScreenClick();
    this.bindScroll();
    this.bindInput();
    new ResizeObserver(() => this.fit()).observe(this.screen);
  }

  bindToolbar() {
    this.menuBtn.onclick = () => document.getElementById('app').classList.toggle('drawer');
    this.answers.onpointerdown = e => e.preventDefault();
    this.choices.onclick = e => {
      const word = e.target.closest('button')?.dataset.word;
      if (!word) return;
      if (this.gk) this.postGk({ type: 'roomdeck-command', command: 'answer', text: word });
      else this.answerChoice(word);
    };
    this.navToggleBtn.onclick = () => this.setNavMode(true);
    this.navBackBtn.onclick = () => this.setNavMode(false);
    this.navKeys.onclick = e => {
      const key = e.target.closest('button')?.dataset.key;
      if (!key) return;
      this.sendNavKey(key);
    };
    this.select.onchange = () => {
      if (this.select.value === RENAME) { this.select.value = this.room || ''; this.renameRoom(); return; }
      if (this.select.value === MENU_OPTION) { this.deck.openMenu(this); return; }
      if (this.select.value.startsWith(GK_OPTION)) {
        const gkName = this.select.value.slice(GK_OPTION.length);
        const g = null;
        const other = this.deck.panes.find(p => p !== this && p.gk === gkName);
        if (g && other) {
          this.deck.swapPanes(this, other);
          return;
        }
        if (g) this.deck.openGk(g, this);
        return;
      }
      const nextRoom = this.select.value;
      const other = this.deck.panes.find(p => p !== this && p.room === nextRoom);
      if (other) {
        this.deck.swapPanes(this, other);
        return;
      }
      this.deck.openRoom(nextRoom, this);
    };
    if (this.answersChatBtn) {
      this.answersChatBtn.onclick = () => {
        if (this.gk) this.postGk({ type: 'roomdeck-view', view: 'chat' });
        else this.setChatPref(this.showingChat() ? 'term' : 'chat');
      };
    }
    this.smaller.onclick = () => (this.isMenuPane ? this.deck.setSideFont(this.deck.sideFontSize() - 1) : this.setFont(this.fontSize() - 1));
    this.bigger.onclick = () => (this.isMenuPane ? this.deck.setSideFont(this.deck.sideFontSize() + 1) : this.setFont(this.fontSize() + 1));
    this.hideBtn.onclick = () => this.deck.removePane(this);
    this.closeBtn.onclick = () => this.closeRoom();
    if (!this.bottomBar) {
      this.progressBtn.onclick = () => this.command('progress');
      this.compactBtn.onclick = () => this.command('compact');
      if (typeof guardTwoStepButton === 'function') {
        guardTwoStepButton(this.wrapupBtn, () => this.command('wrapup'), { armedLabel: 'Press again to wrap up session' });
      } else {
        this.wrapupBtn.onclick = () => this.command('wrapup');
      }
    }
    this.node.addEventListener('mousedown', () => this.deck.setActive(this));
    this.node.addEventListener('pointerdown', () => this.deck.setActive(this));
    this.node.addEventListener('focusin', () => this.deck.setActive(this));
    this.screen.addEventListener('mouseup', () => {
      if (window.getSelection().isCollapsed) this.focus(); else this.copySelection();
    });
    this.screen.addEventListener('copy', e => {
      const text = this.selectedText();
      if (!text || !e.clipboardData) return;
      e.preventDefault();
      e.clipboardData.setData('text/plain', text);
      this.toast();
    });
  }

  bindDrop() {
    this.screen.addEventListener('dragover', e => {
      if (!this.room || ![...e.dataTransfer.types].includes('Files')) return;
      e.preventDefault();
      e.dataTransfer.dropEffect = 'copy';
      this.node.classList.add('dropping');
    });
    this.screen.addEventListener('dragleave', () => this.node.classList.remove('dropping'));
    this.screen.addEventListener('drop', e => {
      this.node.classList.remove('dropping');
      if (!this.room || !e.dataTransfer.files.length) return;
      e.preventDefault();
      this.dropFiles([...e.dataTransfer.files]);
    });
    if (this.chat?.node) {
      this.chat.node.addEventListener('dragover', e => {
        if (!this.room || ![...(e.dataTransfer?.types || [])].includes('Files')) return;
        e.preventDefault();
        e.dataTransfer.dropEffect = 'copy';
        this.node.classList.add('dropping');
      });
      this.chat.node.addEventListener('dragleave', e => {
        if (!this.chat.node.contains(e.relatedTarget)) this.node.classList.remove('dropping');
      });
      this.chat.node.addEventListener('drop', e => {
        this.node.classList.remove('dropping');
        if (!this.room || !e.dataTransfer?.files?.length) return;
        e.preventDefault();
        this.chat.addFiles([...e.dataTransfer.files]);
      });
    }
  }

  bindScreenClick() {
    this.screen.addEventListener('click', e => {
      const a = e.target.closest('a.u');
      if (a) {
        e.preventDefault();
        if (!window.getSelection().isCollapsed) return;
        const url = a.dataset.url || this.fullUrl(a);
        if (/^https?:\/\//.test(url)) window.open(url, '_blank', 'noopener');
        return;
      }
    });
  }

  bindScroll() {
    this.screen.addEventListener('wheel', e => this.onWheel(e), { passive: false });
    this.screen.addEventListener('scroll', () => {
      const dist = this.screen.scrollHeight - this.screen.scrollTop - this.screen.clientHeight;
      if (!this._suppressScreenScroll && this.screen.scrollTop < this._lastScreenScrollTop) {
        this._userScrolledUp = true;
      } else if (dist <= 1) {
        this._userScrolledUp = false;
      }
      this._lastScreenScrollTop = this.screen.scrollTop;
      if (!this.showingChat() && !this.gk && !this.page && !this.isMenuPane) {
        this.updateLatestBtn(this.isScreenScrolledUp());
      }
      if (this.screen.scrollTop <= 2 && this.histLines && !this.historyExhausted()) this.loadHistory();
    });
    let touchY = null;
    this.screen.addEventListener('touchstart', e => {
      touchY = e.touches.length === 1 ? e.touches[0].clientY : null;
    }, { passive: true });
    this.screen.addEventListener('touchmove', e => {
      if (touchY === null || e.touches.length !== 1) return;
      const y = e.touches[0].clientY;
      const dy = y - touchY;
      touchY = y;
      if (this.alt) { this.onWheel({ deltaY: -dy, deltaMode: 0, preventDefault() {} }); return; }
      if (dy > 24 && this.screen.scrollTop <= 2 && !this.historyExhausted()) {
        touchY = null;
        this.loadHistory(-rowHeight(this.fontSize()));
      }
    }, { passive: true });
    const endTouch = () => { touchY = null; };
    this.screen.addEventListener('touchend', endTouch, { passive: true });
    this.screen.addEventListener('touchcancel', endTouch, { passive: true });
  }

  bindInput() {
    const ime = this.ime;
    ime.addEventListener('keydown', e => {
      if (this.scrollKey(e)) { e.preventDefault(); return; }
      const name = keyName(e);
      if (!name) return;
      e.preventDefault();
      this.typed(name === 'Enter');
      send(this, 'keys', name);
    });
    ime.addEventListener('beforeinput', e => {
      if (e.isComposing) return;
      if (e.inputType === 'insertText' && e.data) { e.preventDefault(); this.typed(false); send(this, 'text', e.data); }
      else if (e.inputType === 'insertLineBreak' || e.inputType === 'insertParagraph') { e.preventDefault(); this.typed(true); send(this, 'keys', 'Enter'); }
      else if (e.inputType === 'deleteContentBackward' && !ime.value) { e.preventDefault(); this.typed(false); send(this, 'keys', 'BSpace'); }
    });
    ime.addEventListener('input', e => {
      if (e.isComposing || ime.classList.contains('composing') || !ime.value) return;
      this.typed(false);
      send(this, 'text', ime.value);
      ime.value = '';
    });
    ime.addEventListener('compositionstart', () => {
      ime.classList.add('composing');
      this.imeTarget = this.captureTarget();
    });
    ime.addEventListener('compositionend', e => {
      ime.classList.remove('composing');
      const target = this.imeTarget || this.captureTarget();
      this.imeTarget = null;
      if (e.data && target.room) {
        if (this.isCurrent(target)) this.typed(false);
        send(this, 'text', e.data, target);
      }
      ime.value = '';
    });
    ime.addEventListener('paste', e => {
      e.preventDefault();
      const text = e.clipboardData.getData('text/plain');
      this.typed(false);
      if (text) { send(this, 'text', text); return; }
      const images = [...e.clipboardData.items].filter(i => i.kind === 'file' && i.type.startsWith('image/')).map(i => i.getAsFile()).filter(Boolean);
      if (images.length) this.dropFiles(images, true);
    });
  }

  focus() { if (this.room) this.ime.focus({ preventScroll: true }); }

  hasForeignFocus() {
    if (typeof document.hasFocus === 'function' && !document.hasFocus()) return true;
    const active = document.activeElement;
    if (!active || active === document.body || active === document.documentElement) return false;
    if (active.tagName === 'IFRAME') return true;
    return !this.node.contains(active);
  }

  // Up/Down scroll one line while the view is scrolled back (Shift starts it from the bottom); at the bottom they reach the room.
  // A full-screen app (Claude) keeps its own scroll, so there Shift+Up/Down becomes one wheel step.
  scrollKey(e) {
    if (e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return false;
    if (e.key !== 'ArrowUp' && e.key !== 'ArrowDown') return false;
    if (this.alt) {
      if (!e.shiftKey) return false;
      send(this, 'keys', e.key === 'ArrowUp' ? 'WheelUp' : 'WheelDown');
      return true;
    }
    const s = this.screen;
    if (!e.shiftKey && s.scrollHeight - s.scrollTop - s.clientHeight < 4) return false;
    const line = parseFloat(s.style.getPropertyValue('--ch')) || 20;
    if (e.key === 'ArrowUp') this._userScrolledUp = true;
    if (e.key === 'ArrowUp' && s.scrollTop <= 2 && !this.historyExhausted()) this.loadHistory(-line);
    else s.scrollBy(0, e.key === 'ArrowUp' ? -line : line);
    return true;
  }

  toast() {
    clearTimeout(this.toastTimer);
    this.toastEl.classList.add('on');
    this.toastTimer = setTimeout(() => this.toastEl.classList.remove('on'), 1500);
  }

  selectedText() {
    const sel = window.getSelection();
    if (sel.isCollapsed || !sel.rangeCount) return '';
    return sel.toString();
  }

  async copySelection() {
    const text = this.selectedText();
    if (text && await copyText(text)) this.toast();
  }

  captureTarget() {
    return { room: this.room, sessionRef: this.sessionRef, viewGen: this.viewGen };
  }

  isCurrent(target) {
    return Boolean(target && this.viewGen === target.viewGen && this.room === target.room);
  }

  async uploadDroppedFiles(files, image = false) {
    const target = this.captureTarget();
    if (!target.room) return [];
    const paths = [];
    for (const file of files) {
      try {
        const res = await fetch(`api/drop?name=${encodeURIComponent(file.name)}${image ? '&image=1' : ''}`, {
          method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: file });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || res.status);
        paths.push(shellEscape(data.path));
      } catch (err) {
        if (this.isCurrent(target)) this.fail(`Could not upload ${file.name}: ${err.message}`);
      }
    }
    return paths;
  }

  async uploadImages(files) {
    return this.uploadDroppedFiles(files, true);
  }

  async dropFiles(files, image = false) {
    const target = this.captureTarget();
    const paths = await this.uploadDroppedFiles(files, image);
    if (paths.length) {
      if (this.isCurrent(target)) this.typed();
      send(this, 'text', paths.join(' '), target);
      if (this.isCurrent(target) && !this.hasForeignFocus()) this.focus();
    }
  }

  fontKey() {
    const key = this.room ? `fs:${this.room}` : this.gk ? `fs:gk:${this.gk}` : '';
    return key && isMobile() ? key.replace('fs:', 'fs:m:') : key;
  }

  fontSize() { return this.fontKey() ? clampFs(store.get(this.fontKey(), baseFs())) : baseFs(); }

  setFont(px) {
    if (this.fontKey()) store.set(this.fontKey(), clampFs(px));
    if (this.gk) this.sendView(); else this.applyFont();
  }

  sendView() {
    this.fsVal.textContent = this.fontSize();
    if (!this.frameEl || !this.deck.gkBase) return;
    this.frameEl.contentWindow.postMessage({ type: 'roomdeck-view', fontSize: this.fontSize(), theme: resolveThemeName(currentTheme()) },
      new URL(this.deck.gkBase).origin);
  }

  isAgy() {
    const r = this.room && this.deck.rooms.find(x => x.name === this.room);
    const c = r ? (r.client || '') : '';
    return c.startsWith('agy');
  }

  applyFont() {
    const px = this.fontSize();
    this.fsVal.textContent = px;
    this.node.style.setProperty('--fs', `${px}px`);
    this.screen.style.setProperty('--fs', `${px}px`);
    this.screen.style.setProperty('--ch', `${rowHeight(px)}px`);
    this.fit();
  }

  // Another viewer (phone, second tab) may have resized the room's window since this pane last fitted it.
  refit() {
    if (this.showingChat() || this.screen.hidden) return;
    const dim = this.paneSize();
    if (!dim) return;
    if (this.lastFrameSize === dim.key) {
      this.size = dim.key;
      return;
    }
    this.size = '';
    this.fit();
  }

  paneSize() {
    if (!this.room || this.gk || this.showingChat() || this.screen.hidden) return null;
    const cw = this.measure.getBoundingClientRect().width / 10;
    const ch = rowHeight(this.fontSize());
    if (!cw) return null;
    const cols = Math.floor(this.screen.clientWidth / cw);
    const rows = Math.floor(this.screen.clientHeight / ch);
    if (cols < 20 || rows < 5) return null;
    return { cols, rows, key: `${cols}x${rows}` };
  }

  fit() {
    if (this.showingChat() || this.screen.hidden) return;
    const dim = this.paneSize();
    if (!dim || dim.key === this.size) return;
    this.size = dim.key;
    clearTimeout(this.fitTimer);
    const target = this.captureTarget();
    this.fitTimer = setTimeout(() => {
      this.fitTimer = null;
      if (!this.isCurrent(target)) return;
      this.resizeInFlight = true;
      this.lastResizeAt = Date.now();
      post('api/resize', { room: target.room, session_ref: target.sessionRef, cols: dim.cols, rows: dim.rows })
        .catch(err => {
          if (this.isCurrent(target)) {
            this.size = '';
            this.fail(err.message);
          }
        })
        .finally(() => {
          if (this.isCurrent(target)) {
            this.resizeInFlight = false;
            this.lastResizeAt = Date.now();
          }
        });
    }, 120);
  }

  show(room, claim = true, sessionRef = null) {
    this.viewGen += 1;
    clearTimeout(this.fitTimer);
    this.fitTimer = null;
    clearTimeout(this.reconcileTimer);
    this.reconcileTimer = null;
    this.lastFrameSize = '';
    this.resizeInFlight = false;
    this.lastReconcileAt = 0;
    this.lastReconcileKey = '';
    this._userScrolledUp = false;
    this._lastScreenScrollTop = 0;
    this._suppressScreenScroll = false;
    this.wantedGk = null;
    this.wantedMenu = false;
    this.dropMenu();
    this.dropFrame();
    if (room && claim) this.deck.claims.add(room);
    this.room = room;
    this.sessionRef = room ? (sessionRef || this.deck.roomRef(room) || null) : null;
    this.raw = [];
    this.keys = [];
    this.size = '';
    this.live.textContent = '';
    this.menu = null;
    this.clearHistory();
    this.err.textContent = '';
    this.cwd.textContent = '';
    this.screen.hidden = !room;
    this.chooser.hidden = !!room;
    if (room) this.applyFont(); else this.renderChooser();
    this.applyView();
    this.syncCommands();
    this.deck.changed();
  }

  chatAvailable() {
    return Boolean(this.deck?.chatView && this.room && !this.gk && !this.page && !this.isMenuPane);
  }

  showingChat() {
    return Boolean(this.chat && typeof ChatMode !== 'undefined' &&
      ChatMode.view({ available: this.chatAvailable(), pref: ChatMode.pref(this.room), unbound: this.chat.unbound }) === 'chat');
  }

  setChatPref(value) {
    if (!this.room || typeof ChatMode === 'undefined') return;
    ChatMode.setPref(this.room, value);
    this.applyView({ focus: true });
    if (this.deck?.syncChatAllToggle) this.deck.syncChatAllToggle();
  }

  startPicker({ cli, seq }) {
    this.pickerPending = { cli: cli || '', seq: Number(seq || 0), startedAt: Date.now() };
    this.setChatPref('term');
  }

  updateGkControls() {
    if (!this.gk) return;
    if (this.answersChatBtn) this.answersChatBtn.hidden = false;
    this.updateLatestBtn(Boolean(this.gkScrolledUp));
    this.syncCommands();
  }

  applyView({ focus = false } = {}) {
    if (!this.chat) return;
    if (!this.room || this.gk || this.page || this.isMenuPane) {
      this.chat.close();
      this.chat.node.hidden = true;
      if (this.returnChatBar) this.returnChatBar.hidden = true;
      if (this.gk) this.updateGkControls();
      return;
    }
    const avail = this.chatAvailable();
    if (avail) this.chat.open(this.room); else this.chat.close();
    const showChat = this.showingChat();
    const wasChatHidden = this.chat.node.hidden;
    const wasScreenHidden = this.screen.hidden;
    this.screen.hidden = showChat;
    this.chat.node.hidden = !showChat;
    if (this.answers) this.answers.hidden = !this.room;
    if (this.bottomBar) this.bottomBar.setViewMode(showChat ? 'chat' : 'term');
    if (this.returnChatBar) {
      this.returnChatBar.hidden = showChat || !this.pickerPending || !avail;
    }
    if (this.answersChatBtn) this.answersChatBtn.hidden = !avail || this.chat.unbound;
    if (showChat) {
      this.pickerPending = null;
      clearTimeout(this.fitTimer);
      this.fitTimer = null;
      clearTimeout(this.reconcileTimer);
      this.reconcileTimer = null;
      if (wasChatHidden && !this.chat._userScrolledUp) this.chat.scrollToEnd();
      this.updateLatestBtn(!this.chat.atEnd());
    } else {
      this.updateLatestBtn(this.isScreenScrolledUp());
      this.fit();
      if (focus) this.focus();
    }
    if (wasScreenHidden !== showChat && this.deck?.resubscribe) {
      this.deck.resubscribe();
    }
  }

  isScreenScrolledUp() {
    if (!this.screen || this.screen.hidden) return false;
    return this.screen.scrollHeight - this.screen.scrollTop - this.screen.clientHeight > 2;
  }

  updateLatestBtn(show) {
    if (!this.latestBtn) return;
    this.latestBtn.hidden = !show;
  }

  async respondChatAction(actionId, choice, text = '', expectedCommand = '') {
    const target = this.captureTarget();
    if (!target.room || !target.sessionRef) return { ok: false, error: 'Target room not found' };
    try {
      const payload = { room: target.room, session_ref: target.sessionRef, action_id: actionId, choice };
      if (text) payload.text = text;
      if (expectedCommand) payload.expected_command = expectedCommand;
      const r = await fetch('api/chat/respond', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await r.json().catch(() => ({}));
      if (!r.ok) {
        return {
          ok: false,
          status: r.status,
          stale: Boolean(data.stale),
          error: data.error || `Failed to send response (${r.status})`,
        };
      }
      return { ok: true, ...data };
    } catch (err) {
      return { ok: false, error: err?.message || 'Failed to send response' };
    }
  }

  async submitChat(text) {
    const target = this.captureTarget();
    if (!target.room) return false;
    this.typed();
    return send(this, 'submit', text, target);
  }

  fail(message) { this.err.textContent = message; }

  async topicAction(action) {
    if (this.topicBusy || this.room !== 'main' || !this.deck.conductor) return;
    const target = this.captureTarget();
    const storageKey = 'topic:' + target.sessionRef;
    let request;
    try { request = JSON.parse(sessionStorage.getItem(storageKey)); } catch {}
    if (!request || request.action !== action || (this.deck.topicGeneration && request.generation !== this.deck.topicGeneration)) {
      request = {action, room: 'main', session_ref: target.sessionRef, generation: this.deck.topicGeneration, source: this.deck.topicSource};
    }
    sessionStorage.setItem(storageKey, JSON.stringify(request));
    this.topicBusy = true;
    try {
      while (this.isCurrent(target) && this.deck.conductor) {
        const result = await post('api/topic', request);
        if (!this.isCurrent(target)) break;
        const labels = {draft:'Waiting for Talk draft', receipt:action === 'pend' ? 'Waiting for Talk to record hold' : 'Waiting for Conductor receipt', guide:'Conversation updated — refresh card', done:''};
        this.fail(labels[result.state] || '');
        if (result.state === 'done') {
          sessionStorage.removeItem(storageKey);
          await this.deck.refresh();
          break;
        }
        if (result.state !== 'draft' && result.state !== 'receipt') break;
        await new Promise(resolve => setTimeout(resolve, 3000));
      }
    } catch (err) {
      if (this.isCurrent(target)) this.fail(err.message);
      if (err.httpStatus && err.httpStatus < 500) sessionStorage.removeItem(storageKey);
    } finally {
      this.topicBusy = false;
    }
  }

  syncCommands() {
    const target = this.room || this.gk;
    const hideForChat = this.gk ? this.gkMode !== 'term' : false;
    this.answers.hidden = !target || Boolean(this.gk) || hideForChat;
    const inChat = !this.gk && Boolean(this.showingChat && this.showingChat());
    if (this.choices) this.choices.hidden = inChat;
    const split = this.deck?.conductor === true;
    const showTopics = split && this.room === 'main';
    for (const button of this.topicButtons || []) button.hidden = !showTopics;
    this.answers.classList.toggle('with-topics', showTopics);
    this.navToggleBtn.hidden = !target || inChat;
    if (this.closeBtn) this.closeBtn.hidden = this.gk ? !isGkWorkRoomName(this.gk) : !isPersonalWorkRoom(this.room);
    if (!target) this.setNavMode(false);
  }

  setNavMode(on) {
    const active = Boolean(on && (this.room || this.gk));
    this.answers.classList.toggle('nav-mode', active);
    this.navKeys.hidden = !active;
  }

  sendNavKey(key) {
    if (this.gk) {
      this.postGk({ type: 'roomdeck-command', command: 'keys', key });
      return;
    }
    if (!this.room) return;
    this.typed(key === 'Enter');
    send(this, 'keys', key);
  }

  postGk(message) {
    if (this.frameEl && this.deck.gkBase) this.frameEl.contentWindow.postMessage(message, new URL(this.deck.gkBase).origin);
  }

  command(name) {
    if (this.gk) {
      if (name === 'progress') this.postGk({ type: 'roomdeck-command', command: 'answer', text: COMMAND_TEXT[name] });
      else this.postGk({ type: 'roomdeck-command', command: name });
    } else {
      this.submit(COMMAND_TEXT[name]);
    }
  }

  submit(text) {
    const target = this.captureTarget();
    if (!target.room) return;
    this.typed();
    send(this, 'submit', text, target);
    this.focus();
  }

  // The VM's own cockpit page, loaded by the browser itself; the deck server never touches it (decision 37).
  showGk(entry) {
    entry = null;
    if (!entry) return;
    this.viewGen += 1;
    clearTimeout(this.fitTimer);
    this.fitTimer = null;
    this.wantedGk = null;
    this.wantedMenu = false;
    this.dropMenu();
    this.room = null;
    this.sessionRef = null;
    this.page = null;
    this.gk = entry.name;
    this.gkMode = 'chat';
    this.gkCli = '';
    this.gkScrolledUp = false;
    if (this.gkBrowserBtn) {
      this.gkBrowserBtn.href = `${new URL(entry.url).origin}/board/browser/`;
      this.gkBrowserBtn.hidden = false;
    }
    this.screen.hidden = true;
    this.chooser.hidden = true;
    if (this.chat) this.applyView();
    this.err.textContent = '';
    this.cwd.textContent = new URL(entry.url).host;
    if (!this.frameEl) {
      this.frameEl = el('iframe', 'gk');
      this.node.insertBefore(this.frameEl, this.answers);
    }
    // A frame reused from a report page needs the terminal's permissions before it navigates.
    this.frameEl.setAttribute('allow', 'clipboard-read; clipboard-write');
    this.frameEl.setAttribute('referrerpolicy', 'no-referrer');
    if (!this.frameEl.src.startsWith(entry.url + '&')) {
      this.frameEl.onload = () => { this.sendView(); this.deck.loadGkSummary(); };
      this.frameEl.src = `${entry.url}&fontSize=${this.fontSize()}&theme=${resolveThemeName(currentTheme())}`;
    }
        this.syncCommands();
    this.deck.changed();
  }

  showPage(key) {
    this.viewGen += 1;
    clearTimeout(this.fitTimer);
    this.fitTimer = null;
    this.wantedGk = null;
    this.wantedMenu = false;
    const page = this.deck.reportPage(key);
    if (!page) return;
    this.dropMenu();
    this.dropFrame();
    this.room = null;
    this.sessionRef = null;
    this.page = key;
    this.screen.hidden = true;
    this.chooser.hidden = true;
    if (this.chat) this.applyView();
    this.err.textContent = '';
    this.cwd.textContent = page.title;
    this.frameEl = el('iframe', 'gk');
    this.frameEl.setAttribute('referrerpolicy', 'no-referrer');
    this.node.insertBefore(this.frameEl, this.answers);
    this.frameEl.src = page.url;
        this.syncCommands();
    this.deck.changed();
  }

  dropFrame() {
    if (this.frameEl) { this.frameEl.remove(); this.frameEl = null; }
    this.gk = null;
    this.gkMode = null;
    this.gkCli = '';
    this.gkScrolledUp = false;
    if (this.gkBrowserBtn) this.gkBrowserBtn.hidden = true;
    this.page = null;
      }

  showMenu() {
    this.viewGen += 1;
    clearTimeout(this.fitTimer);
    this.fitTimer = null;
    for (const p of this.deck.panes) {
      if (p !== this && p.isMenuPane) p.show(null, false);
    }
    this.wantedGk = null;
    this.wantedMenu = false;
    this.dropFrame();
    this.room = null;
    this.sessionRef = null;
    this.raw = [];
    this.keys = [];
    this.size = '';
    this.menu = null;
    this.clearHistory();
    this.err.textContent = '';
    this.cwd.textContent = '';
    this.screen.hidden = true;
    this.chooser.hidden = true;
    if (this.chat) this.applyView();
    this.isMenuPane = true;
    this.node.classList.add('menu-pane');
    const side = document.getElementById('side');
    if (side) this.menuSlot.appendChild(side);
    this.menuSlot.hidden = false;
    // Usage default height is measured from row offsets, which read 0 while #side was parked hidden.
    if (this.deck.usage) renderUsage(this.deck.usage);
    this.syncCommands();
    this.deck.changed();
  }

  dropMenu() {
    if (!this.isMenuPane) return;
    this.isMenuPane = false;
    this.node.classList.remove('menu-pane');
    this.menuSlot.hidden = true;
    const side = document.getElementById('side');
    const park = document.getElementById('side-park');
    if (side && park && side.parentElement === this.menuSlot) park.appendChild(side);
  }

  frame(f) {
    if (this.showingChat() || this.screen.hidden) return;
    this.err.textContent = '';
    if (f.full) this.raw = [];
    for (const [i, line] of Object.entries(f.lines)) this.raw[Number(i)] = line;
    this.raw.length = f.total;
    this.alt = f.alt;
    this.wheel = f.wheel;
    this.cols = f.cols;
    this.cwd.textContent = f.cwd;
    this.lastFrameSize = (f.cols > 0 && f.rows > 0) ? `${f.cols}x${f.rows}` : '';
    const dim = (!this.fitTimer && !this.resizeInFlight) ? this.paneSize() : null;
    if (dim && this.lastFrameSize && this.lastFrameSize !== dim.key) {
      const now = Date.now();
      const cooledDown = this.lastReconcileKey !== dim.key || (now - this.lastReconcileAt >= 2000);
      if (cooledDown) {
        if (f.full) {
          clearTimeout(this.reconcileTimer);
          this.reconcileTimer = null;
          this.lastReconcileKey = dim.key;
          this.lastReconcileAt = now;
          this.refit();
        } else {
          // Defer resize reconciliation during incremental streaming output to avoid mid-stream SIGWINCH line drops.
          clearTimeout(this.reconcileTimer);
          const target = this.captureTarget();
          this.reconcileTimer = setTimeout(() => {
            this.reconcileTimer = null;
            if (!this.isCurrent(target)) return;
            const cur = (!this.fitTimer && !this.resizeInFlight) ? this.paneSize() : null;
            if (cur && this.lastFrameSize && this.lastFrameSize !== cur.key) {
              this.lastReconcileKey = cur.key;
              this.lastReconcileAt = Date.now();
              this.refit();
            }
          }, 500);
        }
      }
    } else if (this.reconcileTimer && dim && this.lastFrameSize === dim.key) {
      clearTimeout(this.reconcileTimer);
      this.reconcileTimer = null;
    }
    const changed = Object.keys(f.lines).length > 0;
    if (changed) this.frameSeq += 1;
    const prevScrollTop = this.screen.scrollTop;
    const atBottom = !this._userScrolledUp && (this.screen.scrollHeight - this.screen.scrollTop - this.screen.clientHeight < 4);
    let histCleared = false;
    if (atBottom && !this.histPending && (this.histLines || this.histAllFrame >= 0) && changed) {
      this.clearHistory();
      histCleared = true;
    }
    this.render();
    this.lastCursor = f.cursor;
    this.lastShowCursor = f.showCursor;
    this.placeCursor(f.cursor, f.showCursor);
    if (atBottom) {
      this._suppressScreenScroll = true;
      this.screen.scrollTop = this.screen.scrollHeight;
      this._lastScreenScrollTop = this.screen.scrollTop;
      this._suppressScreenScroll = false;
    } else if (!histCleared && this.screen.scrollTop !== prevScrollTop) {
      this._suppressScreenScroll = true;
      this.screen.scrollTop = prevScrollTop;
      this._lastScreenScrollTop = this.screen.scrollTop;
      this._suppressScreenScroll = false;
    }
  }

  lineAt(i) {
    return this.live.children[i];
  }

  render() {
    const count = this.raw.length;
    while (this.live.children.length < count) this.live.appendChild(el('div', 'ln'));
    while (this.live.children.length > count) this.live.lastChild.remove();
    const agy = this.isAgy();
    renderParsedLines(this.raw, { agy, agyLimit: count, keys: this.keys, getLine: i => this.lineAt(i) });
    this.keys.length = count;
  }

  answerChoice(word) {
    if (!this.room) return;
    if (this.chat?.pendingAction) {
      this.chat.respondAction(this.chat.pendingAction.id, word);
      return;
    }
    this.submit(word);
  }

  caretLeft(line, col) {
    const walker = document.createTreeWalker(line, NodeFilter.SHOW_TEXT);
    const range = document.createRange();
    let c = 0, lastNode = null;
    while (walker.nextNode()) {
      const node = walker.currentNode;
      let off = 0;
      for (const ch of node.data) {
        if (c >= col) { range.setStart(node, off); range.setEnd(node, off + ch.length); return range.getBoundingClientRect().left; }
        c += cellWidth(ch); off += ch.length;
      }
      lastNode = node;
    }
    const cw = this.measure.getBoundingClientRect().width / 10;
    if (!lastNode) return line.getBoundingClientRect().left + col * cw;
    range.selectNodeContents(lastNode);
    return range.getBoundingClientRect().right + (col - c) * cw;
  }

  placeCursor([x, y], visible) {
    const line = this.lineAt(y);
    if (!line) return;
    const base = this.screen.getBoundingClientRect();
    const left = this.caretLeft(line, x) - base.left;
    const top = line.getBoundingClientRect().top - base.top + this.screen.scrollTop;
    for (const node of [this.cursor, this.ime]) { node.style.left = `${left}px`; node.style.top = `${top}px`; }
    this.cursor.hidden = !visible;
  }

  fullUrl(a) {
    return a.dataset?.url || a.href || a.textContent || '';
  }

  onWheel(e) {
    if (this.alt && this.wheel) {
      e.preventDefault();
      const line = rowHeight(this.fontSize());
      this.wheelRest = (this.wheelRest || 0) + (e.deltaMode === 1 ? e.deltaY * line : e.deltaMode === 2 ? e.deltaY * this.screen.clientHeight : e.deltaY);
      if (Math.abs(this.wheelRest) < line) return;
      const up = this.wheelRest < 0;
      this.wheelRest %= line;
      send(this, 'keys', up ? 'WheelUp' : 'WheelDown');
      return;
    }
    if (this.alt) {
      e.preventDefault();
      const now = Date.now();
      if (now - (this.lastPage || 0) > 120) { this.lastPage = now; send(this, 'keys', e.deltaY < 0 ? 'PageUp' : 'PageDown'); }
      return;
    }
    const line = rowHeight(this.fontSize());
    const dy = e.deltaMode === 1 ? e.deltaY * line : e.deltaMode === 2 ? e.deltaY * this.screen.clientHeight : e.deltaY;
    if (dy < 0 && this.screen.scrollHeight > this.screen.clientHeight) this._userScrolledUp = true;
    if (dy < 0 && this.screen.scrollTop <= 2 && !this.historyExhausted()) {
      e.preventDefault();
      this.loadHistory(Math.min(dy, -line));
    }
  }

  historyExhausted() { return this.histAllFrame === this.frameSeq; }

  async loadHistory(deltaPx = 0) {
    if (!this.room) return;
    if (this.histPending) {
      await this.histPending;
      if (deltaPx < 0) this.screen.scrollBy(0, deltaPx);
      return;
    }
    if (this.historyExhausted()) return;
    const room = this.room;
    const gen = this.histGen;
    const seq = this.frameSeq;
    const want = HISTORY_STEP;
    const task = (async () => {
      try {
        const res = await fetch(`api/history?room=${encodeURIComponent(room)}&lines=${want}`);
        const data = await res.json();
        if (!res.ok || room !== this.room || gen !== this.histGen) return;
        const fromBottom = this.screen.scrollHeight - this.screen.scrollTop;
        this.hist.textContent = '';
        renderParsedLines(data.lines, {
          agy: this.isAgy(),
          getLine: () => {
            const line = el('div', 'ln');
            this.hist.appendChild(line);
            return line;
          },
        });
        this.histLines = data.lines.length;
        this.histAllFrame = seq;
        if (data.lines.length) this.screen.scrollTop = Math.max(0, this.screen.scrollHeight - fromBottom + deltaPx);
      } catch (err) {
        this.fail(err.message);
      } finally {
        if (this.histPending === task) this.histPending = null;
      }
    })();
    this.histPending = task;
    await task;
  }

  clearHistory() {
    this.hist.textContent = '';
    this.histLines = 0;
    this.histAllFrame = -1;
    this.histPending = null;
    this.histGen += 1;
  }

  typed() {
    if (this.histLines || this.histAllFrame >= 0) this.clearHistory();
    this._userScrolledUp = false;
    this._suppressScreenScroll = true;
    this.screen.scrollTop = this.screen.scrollHeight;
    this._lastScreenScrollTop = this.screen.scrollTop;
    this._suppressScreenScroll = false;
  }

  async renameRoom() {
    const target = this.captureTarget();
    if (!target.room) return;
    const current = this.deck.rooms.find(r => r.name === target.room)?.label || '';
    const label = prompt(`Name for ${roomDisplayName(target.room)}`, current);
    if (label === null) return;
    try {
      await post('api/label', { room: target.room, session_ref: target.sessionRef, label });
      await this.deck.refresh();
    } catch (err) {
      if (this.isCurrent(target)) this.fail(err.message);
    }
  }

  async closeRoom() {
    if (this.gk) {
      const session = this.gk;
      const viewGen = this.viewGen;
      const res = await this.deck.closeGkRoom(session);
      if (!res) return;
      if (!res.ok) {
        if (this.viewGen === viewGen && this.gk === session) this.fail(res.error || 'Could not close room');
        return;
      }
      if (this.viewGen === viewGen && this.gk === session) this.deck.removePane(this);
      return;
    }
    const target = this.captureTarget();
    try {
      await this.deck.closePersonalRoom(target.room, target.sessionRef);
    } catch (err) {
      if (this.isCurrent(target)) this.fail(err.message);
    }
  }

  // Everything this pane can show, in the side bar's order; what another pane shows is faint and moves here.
  renderChooser() {
    const d = this.deck;
    this.chooser.textContent = '';
    const holders = new Map();
    for (const p of d.panes.filter(p => p !== this)) {
      if (p.room) holders.set(`r:${p.room}`, p);
      if (p.gk) holders.set(`g:${p.gk}`, p);
      if (p.page) holders.set(`p:${p.page}`, p);
      if (p.isMenuPane) holders.set('m:menu', p);
    }
    const section = title => this.chooser.appendChild(el('div', 'sec-title', title));
    const item = (key, state, name, label, open) => {
      const b = el('button', holders.has(key) ? 'pick elsewhere' : 'pick');
      b.append(el('span', state ? `dot on state-${state}` : 'dot'), el('span', 'name', name));
      if (label) b.appendChild(el('span', 'label', label));
      b.onclick = () => {
        const holder = holders.get(key);
        if (holder) holder.show(null);
        d.setActive(this);
        open();
      };
      this.chooser.appendChild(b);
    };
    section('MENU');
    item('m:menu', '', 'Menu', 'Rooms / Remind / Status', () => this.showMenu());
    const byName = Object.fromEntries(d.rooms.map(r => [r.name, r]));
    const order = [byName.main, d.conductor ? byName.conductor : byName.watch, ...d.rooms.filter(r => r.room && !['main', 'watch', 'conductor'].includes(r.name)),
      ...d.rooms.filter(r => !r.room)].filter(Boolean);
    section('ROOMS');
    for (const r of order) item(`r:${r.name}`, r.state, roomDisplayName(r.name), roomDetail(r.name, r.label), () => { this.show(r.name); if (!this.showingChat()) this.focus(); });
    const make = iconButton(ICONS.plus, 'New room', 'New room', 'pick add');
    make.onclick = () => { d.setActive(this); d.newRoom(); };
    this.chooser.appendChild(make);
  }
}

const WIN_LABELS = { session: '5h', weekly_all: '7d', weekly_scoped: 'Scoped', '3p-5h': 'Other 5h', '3p-7d': 'Other 7d', 'argon-7d': 'Argon 7d' };
const WIN_HOURS = { session: 5, '5h': 5, '3p-5h': 5, weekly_all: 168, weekly_scoped: 168, '7d': 168, '3p-7d': 168, 'argon-7d': 168 };

function resetSeconds(reset) { return reset > 1e12 ? reset / 1000 : reset; }

function untilText(reset, now) {
  if (reset <= 0) return '';
  const left = Math.floor(resetSeconds(reset) - now);
  if (left <= 0) return '0m';
  const d = Math.floor(left / 86400), h = Math.floor(left % 86400 / 3600), m = Math.floor(left % 3600 / 60);
  return d ? `${d}d${h}h` : h ? `${h}h${m}m` : `${m}m`;
}

function resetDateTimeText(reset) {
  if (reset <= 0) return '';
  const dt = new Date(resetSeconds(reset) * 1000);
  if (!Number.isFinite(dt.getTime())) return '';
  const mm = String(dt.getMonth() + 1).padStart(2, '0');
  const dd = String(dt.getDate()).padStart(2, '0');
  const hh = String(dt.getHours()).padStart(2, '0');
  const mi = String(dt.getMinutes()).padStart(2, '0');
  return `${mm}/${dd} ${hh}:${mi}`;
}

// Where an even burn would be now, as a percentage of the window; null when the window length is unknown.
function evenPoint(win, reset, now) {
  const hours = WIN_HOURS[win];
  if (!hours || reset <= 0) return null;
  const end = resetSeconds(reset), start = end - hours * 3600;
  return now < start || now > end ? null : (now - start) / (end - start) * 100;
}

function paceHue(p, e) {
  if (e === null) return (100 - p) * 1.2;
  if (p >= 100) return 0;
  if (e <= 0) return p <= 0 ? 120 : 0;
  if (p <= e) return 120 - 60 * (p / e);
  return 100 - e <= 0 ? 0 : 60 * (1 - (p - e) / (100 - e));
}

function usageStatusText(agent) {
  const d = String(agent.detail || '').toLowerCase();
  if (d === 'http-401' || d === 'http-403' || d === 'no-token' || d === 'auth-error' || d === 'token-expired') {
    return 'Re-auth needed';
  }
  if (d === 'http-429' || d === 'backoff-active' || d === 'cli-throttle') {
    return 'Rate-limited';
  }
  if (agent.stale) return 'Stale';
  return agent.ok ? (agent.detail || '') : 'Fetch failed';
}

function renderUsage(data) {
  deck.usage = data;
  const box = document.getElementById('usage');
  const sec = document.getElementById('usage-sec');
  box.textContent = '';
  const folded = Boolean(store.get('usageFolded', false));
  if (sec) sec.classList.toggle('is-folded', folded);
  const hdr = el('div', 'usage-head');
  const foldBtn = document.createElement('button');
  foldBtn.type = 'button';
  foldBtn.className = 'usage-fold-btn';
  foldBtn.setAttribute('aria-expanded', String(!folded));
  foldBtn.textContent = (folded ? '▸ ' : '▾ ') + 'Usage';
  foldBtn.onclick = () => {
    store.set('usageFolded', !folded);
    renderUsage(data);
  };
  hdr.appendChild(foldBtn);
  box.appendChild(hdr);
  if (folded) return;
  const now = Date.now() / 1000;
  let agentCount = 0;
  let thirdLastRow = null;
  for (const a of data.agents) {
    if (!a.windows.length && a.ok && !a.detail) continue;
    agentCount++;
    const isErr = !a.ok;
    box.appendChild(el('div', `acct${a.ok && !a.stale ? '' : isErr ? ' err' : ' stale'}`, a.label));
    if (!a.windows.length) {
      const row = el('div', `win status-only${isErr ? ' err' : ' stale'}`);
      const msg = el('span', 'status-msg', usageStatusText(a));
      if (a.detail) msg.title = a.detail;
      row.appendChild(msg);
      box.appendChild(row);
      if (agentCount === 3) thirdLastRow = row;
      continue;
    }
    for (const w of a.windows) {
      const credit = w.win.startsWith('credit ');
      const rawPct = Math.max(0, Number(w.pct) || 0);
      const pct = Math.min(100, rawPct);
      const over = credit && rawPct > 100;
      const even = credit ? null : evenPoint(w.win, Number(w.reset) || 0, now);
      const row = el('div', `win${a.ok && !a.stale ? '' : ' stale'}${over ? ' over' : ''}`);
      const track = el('div', 'trk');
      const fill = el('div', 'fil');
      if (over) {
        const cap = (100 / rawPct) * 100;
        fill.style.width = `${cap.toFixed(2)}%`;
        fill.style.background = `hsl(${paceHue(100, null).toFixed(1)},78%,48%)`;
        track.appendChild(fill);
        const overFill = el('div', 'fil over');
        overFill.style.left = `${cap.toFixed(2)}%`;
        overFill.style.width = `${(100 - cap).toFixed(2)}%`;
        track.appendChild(overFill);
        const mark = el('div', 'pc cap');
        mark.style.left = `${cap.toFixed(2)}%`;
        track.appendChild(mark);
      } else {
        fill.style.width = `${pct}%`;
        fill.style.background = `hsl(${paceHue(pct, even).toFixed(1)},78%,48%)`;
        track.appendChild(fill);
        if (even !== null) { const mark = el('div', 'pc'); mark.style.left = `${even}%`; track.appendChild(mark); }
      }
      // 'credit <balance>' (Vercel) or 'credit <name> <balance>' (GCP).
      const creditParts = credit ? w.win.slice(7).split(' ') : [];
      const creditName = creditParts.length > 1 ? creditParts[0] : 'credit';
      const resetLabel = credit ? creditParts[creditParts.length - 1] : resetDateTimeText(Number(w.reset) || 0);
      row.append(
        el('span', 'l', credit ? creditName : WIN_LABELS[w.win] || w.win),
        el('span', 'v', `${Math.round(over ? rawPct : pct)}%`),
        track,
        el('span', 'r', resetLabel || ''),
      );
      box.appendChild(row);
      if (agentCount === 3) thirdLastRow = row;
    }
  }
  if (thirdLastRow) {
    const h = thirdLastRow.offsetTop + thirdLastRow.offsetHeight + 2;
    if (h > 60) {
      box.style.setProperty('--usage-default-h', `${h}px`);
    }
  }
}

function renderLoad(d) {
  deck.load = d;
  renderMachine();
}

function buildLocalMetrics(d) {
  const values = el('span', 'machine-metrics');
  const item = (iconPaths, label, value, tooltipValue, warn) => {
    const it = el('span', warn ? 'machine-metric warn' : 'machine-metric');
    const tip = `${label}: ${tooltipValue}`;
    it.title = tip;
    it.setAttribute('aria-label', tip);
    it.append(svgIcon(iconPaths, 'machine-ico'), el('b', '', value));
    values.appendChild(it);
  };
  const cpuText = !d || d.cpu === null || d.cpu === undefined ? '—' : `${d.cpu}%`;
  const memText = !d || d.memory === null || d.memory === undefined ? '—' : `${d.memory}%`;
  const diskText = !d || d.diskFreeGb === null || d.diskFreeGb === undefined ? '—' : `${d.diskFreeGb}GB`;
  item(ICONS.cpu, 'CPU', cpuText, cpuText, Boolean(d && d.cpu !== null && d.cpu >= 90));
  item(ICONS.mem, 'Mem', memText, memText, Boolean(d && d.memory !== null && d.memory >= 85));
  item(ICONS.disk, 'Disk', diskText, `${diskText} free`, Boolean(d && d.diskFreeGb !== null && d.diskFreeGb < 80));
  return values;
}

function appendLocalHeader(hdr, workingCount = 0) {
  hdr.textContent = '';
  hdr.appendChild(el('b', 'machine-name', 'Local'));
  if (workingCount > 0) {
    const pill = el('span', 'working-count', `${workingCount} running`);
    pill.title = `${workingCount} work room(s) currently running`;
    hdr.appendChild(pill);
  }
  hdr.appendChild(buildLocalMetrics(deck.load));
}

function renderMachine() {
  const box = document.getElementById('load');
  if (box) box.textContent = '';
  const loadSec = document.getElementById('load-sec');
  if (loadSec) loadSec.hidden = true;
  const localHdr = document.getElementById('local-machine-hdr');
  if (localHdr) {
    const workingCount = typeof deck.workingWorkRooms === 'function' ? deck.workingWorkRooms().length : 0;
    appendLocalHeader(localHdr, workingCount);
  }
}

document.addEventListener('keydown', e => {
  if (!(e.ctrlKey || e.metaKey) || e.key.toLowerCase() !== 'c') return;
  const sel = window.getSelection();
  const pane = deck.panes.find(p => !sel.isCollapsed && p.screen.contains(sel.anchorNode));
  if (!pane) return;
  e.preventDefault();
  pane.copySelection();
});

const deck = {
  root: null,
  panes: [],
  active: null,
  rooms: [],
  cases: null,
  expandedCaseProjects: new Set(),
  asks: [],
  sideTab: 'room',
  returnRoom: null,
  buildId: null,
  pendingReload: false,
  lastInputAt: 0,
  gk: [],
  gkSummary: { rooms: {}, states: {}, statesAt: 0, at: 0, completed: [] },
  completed: [],
  donePopover: null,
  _doneHoverTimer: null,
  gkSummaryFrame: null,
  gkSummaryLoaded: 0,
  gkSummaryReady: false,
  gkPostQueue: [],
  gkPendingOps: new Map(),
  gkPendingOpen: null,
  gkOpenInFlight: false,
  gkClosingSessions: new Set(),
  gkDialogGen: 0,
  gkOpSeq: 0,
  clients: [],
  home: '',
  source: null,
  sourceRooms: '',
  claims: new Set(),

  init() {
    this.restore();
    this.bindTabs();
    this.bindSideResizer();
    this.bindTaskGuide();
    const markInput = () => { this.lastInputAt = Date.now(); };
    for (const ev of ['keydown', 'beforeinput', 'input', 'compositionstart', 'pointerdown', 'touchstart']) {
      window.addEventListener(ev, markInput, { capture: true, passive: true });
    }
    document.addEventListener('visibilitychange', () => {
      if (document.hidden) this.disconnect();
      else {
        this.resubscribe();
        this.refitAll();
      }
    });
    document.fonts?.ready?.then(() => this.refitAll());
    this._needsInitialPaneRestore = true;
    this.refresh();
    window.addEventListener('focus', () => {
      this.refitAll();
      this.refreshGkIfEmpty();
    });
    setInterval(() => this.refresh(), 10000);
    this.poll('api/usage', renderUsage, 60000, () => { document.getElementById('usage').textContent = ''; });
    this.poll('api/load', renderLoad, 5000);
    this.bindView();
  },

  bindTabs() {
    const saved = store.get('sideTab', 'room');
    this.sideTab = SIDE_TABS.includes(saved) ? saved : 'room';
    for (const b of document.querySelectorAll('.tabs button')) {
      b.onclick = () => this.selectTab(b.dataset.v);
    }
    this.applyTab();
  },

  selectTab(v) {
    if (!SIDE_TABS.includes(v)) return;
    this.sideTab = v;
    store.set('sideTab', v);
    this.applyTab();
    if (this._dirtyTabs && this._dirtyTabs.has(v)) {
      this._dirtyTabs.delete(v);
      const shown = new Set(this.panes.map(p => p.room));
      const byName = Object.fromEntries(this.rooms.map(r => [r.name, r]));
      if (v === 'remind') this.renderRemindView();
      else if (v === 'room') this.renderRoomView(shown, byName);
    }
  },

  applyTab() {
    for (const b of document.querySelectorAll('.tabs button')) {
      b.setAttribute('aria-selected', String(b.dataset.v === this.sideTab));
    }
    for (const v of SIDE_TABS) {
      const elV = document.getElementById(`v-${v}`);
      if (elV) elV.hidden = v !== this.sideTab;
    }
  },

  restore() {
    const build = node => {
      if (node && node.dir && node.a && node.b) return { dir: node.dir, a: build(node.a), b: build(node.b) };
      const pane = new Pane(this);
      pane.wanted = node && node.room;
      pane.wantedGk = node && node.gk;
      pane.wantedPage = node && node.page;
      pane.wantedMenu = Boolean(node && node.menu);
      return { pane };
    };
    const saved = store.get(`win:${slot}`, null);
    this.root = build(saved && saved.tree);
    this.layout();
    this.setActive(this.panes[0]);
  },

  serialize(node) {
    if (node.pane) {
      if (node.pane.isMenuPane || node.pane.wantedMenu) return { menu: true };
      return node.pane.gk || node.pane.wantedGk ? { gk: node.pane.gk || node.pane.wantedGk } : node.pane.page ? { page: node.pane.page } : { room: node.pane.room };
    }
    return { dir: node.dir, a: this.serialize(node.a), b: this.serialize(node.b) };
  },

  leaves(node, out = []) {
    if (node.pane) out.push(node.pane); else { this.leaves(node.a, out); this.leaves(node.b, out); }
    return out;
  },

  // Addendum 5: a split's share along its direction = panes stacked that way on each side.
  count(node, dir) { return node.dir === dir ? this.count(node.a, dir) + this.count(node.b, dir) : 1; },

  layout() {
    const host = document.getElementById('panes');
    const render = node => {
      if (node.pane) { node.el = node.pane.node; node.el.style.flex = ''; return node.el; }
      const box = el('div', `split ${node.dir}`);
      const a = render(node.a), b = render(node.b);
      const bar = el('div', `divider ${node.dir}`);
      a.style.flex = `${this.count(node.a, node.dir)} 1 0px`;
      b.style.flex = `${this.count(node.b, node.dir)} 1 0px`;
      box.append(a, bar, b);
      this.bindDivider(bar, box, a, b, node.dir);
      node.el = box;
      return box;
    };
    const top = render(this.root);
    top.style.flex = '';
    host.replaceChildren(top);
    this.panes = this.leaves(this.root);
  },

  bindDivider(bar, box, a, b, dir) {
    bindPointerDrag(bar, e => {
      e.preventDefault();
      const row = dir === 'row';
      const ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect();
      const start = row ? ra.left : ra.top;
      const total = row ? rb.right - ra.left : rb.bottom - ra.top;
      const size = row ? bar.offsetWidth : bar.offsetHeight;
      return {
        move: ev => {
          const first = Math.max(60, Math.min(total - size - 60, (row ? ev.clientX : ev.clientY) - start));
          a.style.flex = `${first} 1 0px`;
          b.style.flex = `${total - size - first} 1 0px`;
        },
      };
    });
  },

  findParent(target, node = this.root, parent = null) {
    if (node === target) return { parent };
    if (node.pane) return null;
    return this.findParent(target, node.a, node) || this.findParent(target, node.b, node);
  },

  leafOf(pane, node = this.root) {
    if (node.pane) return node.pane === pane ? node : null;
    return this.leafOf(pane, node.a) || this.leafOf(pane, node.b);
  },

  replaceNode(oldNode, newNode) {
    const { parent } = this.findParent(oldNode);
    if (!parent) this.root = newNode;
    else if (parent.a === oldNode) parent.a = newNode;
    else parent.b = newNode;
  },

  split(pane, side) {
    const leaf = this.leafOf(pane);
    const fresh = { pane: new Pane(this) };
    const dir = side === 'left' || side === 'right' ? 'row' : 'col';
    const first = side === 'left' || side === 'up';
    this.replaceNode(leaf, { dir, a: first ? fresh : leaf, b: first ? leaf : fresh });
    this.layout();
    fresh.pane.show(null);
    this.setActive(fresh.pane);
    return fresh.pane;
  },

  targetPane(pane) {
    if (pane) return pane;
    if (isMobile()) return this.active;
    const isEmpty = p => !p.room && !p.gk && !p.page && !p.isMenuPane;
    if (this.active && isEmpty(this.active)) return this.active;
    const empty = this.panes.find(isEmpty);
    if (empty) return empty;
    const base = this.active || this.panes[this.panes.length - 1];
    const side = base.node.clientWidth >= Math.max(520, base.node.clientHeight) ? 'right' : 'down';
    return this.split(base, side);
  },

  menuTargetPane() {
    if (!isMobile() && this.active && this.active.isMenuPane && this.panes.length > 1) {
      return this.panes.find(p => !p.isMenuPane) || this.active;
    }
    return this.active;
  },

  removePane(pane) {
    if (!pane || !this.panes.includes(pane)) return;
    pane.dropMenu();
    if (this.panes.length === 1) { pane.show(null); return; }
    clearTimeout(pane.fitTimer);
    pane.fitTimer = null;
    if (typeof pane.dropFrame === 'function') pane.dropFrame();
    pane.room = null;
    pane.sessionRef = null;
    pane.viewGen = (pane.viewGen || 0) + 1;
    const leaf = this.leafOf(pane);
    if (!leaf) return;
    const found = this.findParent(leaf);
    if (!found || !found.parent) return;
    const { parent } = found;
    this.replaceNode(parent, parent.a === leaf ? parent.b : parent.a);
    this.layout();
    if (this.active === pane) this.setActive(this.panes[0]);
    this.changed();
  },

  setActive(pane) {
    this.active = pane;
    for (const p of this.panes) p.node.classList.toggle('inactive', p !== pane && this.panes.length > 1);
    pane.refit();
  },

  refitAll() {
    for (const p of this.panes) p.refit();
  },

  changed() {
    store.set(`win:${slot}`, { tree: this.serialize(this.root) });
    this.renderRooms();
    this.resubscribe();
  },

  resubscribe() {
    clearTimeout(this.subTimer);
    this.subTimer = setTimeout(() => this.connect(), 30);
  },

  connect() {
    if (document.hidden) return;
    const activePanes = this.panes.filter(p => p.room && !p.showingChat());
    const rooms = [...new Set(activePanes.map(p => p.room))].sort().join(',');
    if (this.source && rooms === this.sourceRooms) return;
    this.disconnect();
    this.sourceRooms = rooms;
    if (!rooms) return;
    const claim = [...this.claims].filter(r => activePanes.some(p => p.room === r)).join(',');
    this.claims.clear();
    const source = new EventSource(`api/stream?rooms=${encodeURIComponent(rooms)}&win=${winId}&claim=${encodeURIComponent(claim)}`);
    const paneOf = room => this.panes.find(p => p.room === room);
    source.onopen = () => this.refitAll();
    source.addEventListener('moved', e => {
      const p = paneOf(JSON.parse(e.data).room);
      if (p) this.removePane(p);
    });
    source.onmessage = e => { const f = JSON.parse(e.data); const p = paneOf(f.room); if (p) p.frame(f); };
    source.addEventListener('failure', e => {
      const f = JSON.parse(e.data);
      const p = paneOf(f.room);
      if (p) p.fail(`Cannot capture screen: ${f.error}`);
    });
    source.onerror = () => {
      // The browser's own retry would reuse the claim and take the room back from a live window.
      if (claim) { this.disconnect(); setTimeout(() => this.resubscribe(), 1000); return; }
      for (const p of this.panes) if (p.room && !p.showingChat()) p.fail('Cannot capture screen: disconnected');
    };
    this.source = source;
  },

  disconnect() {
    if (this.source) { this.source.close(); this.source = null; }
    this.sourceRooms = '';
  },

  poll(path, render, every, onFail) {
    const run = async () => {
      try {
        const res = await fetch(path);
        if (!res.ok) throw new Error(res.status);
        render(await res.json());
      } catch {
        if (onFail) onFail();
      }
    };
    run();
    setInterval(run, every);
  },

  _refreshSeq: 0,
  _appliedRefreshSeq: 0,
  _needsInitialPaneRestore: false,

  _applyInitialPanes() {
    const names = new Set(this.rooms.map(r => r.name));
    for (const p of this.panes) {
      if (p.wantedGk) continue;
      if (p.wantedMenu) p.showMenu();
      else if (this.reportPage(p.wantedPage)) p.showPage(p.wantedPage);
      else p.show(p.wanted && names.has(p.wanted) ? p.wanted : null, false);
    }
    if (this.panes.length === 1 && !this.panes[0].wantedGk && !this.panes[0].isMenuPane && !this.panes[0].room && !this.panes[0].gk && !this.panes[0].page && names.has('main')) {
      this.panes[0].show('main', false);
    }
  },

  async refresh() {
    const seq = ++this._refreshSeq;
    try {
      const parts = [];
      if (this._casesHash) parts.push(`cases_hash=${encodeURIComponent(this._casesHash)}`);
      if (this._asksHash) parts.push(`asks_hash=${encodeURIComponent(this._asksHash)}`);
      const url = parts.length ? `api/snapshot?${parts.join('&')}` : 'api/snapshot';
      const headers = {};
      if (this._snapshotEtag) headers['If-None-Match'] = this._snapshotEtag;
      const res = await fetch(url, { headers });
      if (res.status === 304) return;
      if (!res.ok) throw new Error(res.status);
      const etag = res.headers?.get?.('ETag');
      if (etag) this._snapshotEtag = etag;
      const data = await res.json();
      if (seq <= this._appliedRefreshSeq) return;
      if (!data || !Array.isArray(data.rooms)) throw new Error('bad snapshot');
      this._appliedRefreshSeq = seq;
      if (data.casesHash) this._casesHash = data.casesHash;
      if (data.asksHash) this._asksHash = data.asksHash;
      if (data.cases !== undefined && data.cases !== null) {
        this.cases = data.cases;
      }
      if (Array.isArray(data.asks)) {
        this.asks = data.asks;
      }
      if (Array.isArray(data.seenNotices)) {
        this.seenNotices = data.seenNotices;
      }
      if (data.buildId) {
        if (this.buildId && this.buildId !== data.buildId) this.pendingReload = true;
        this.buildId = data.buildId;
      }
      if (this.pendingReload && (document.hidden || Date.now() - this.lastInputAt >= 10000)) {
        this.pendingReload = false;
        this.reloadPage();
        return;
      }
      if (data.topicGeneration && this.topicGeneration && data.topicGeneration !== this.topicGeneration) {
        try {
          for (let i = sessionStorage.length - 1; i >= 0; i--) {
            const k = sessionStorage.key(i);
            if (k && k.startsWith('topic:')) sessionStorage.removeItem(k);
          }
        } catch {}
      }
      this.conductor = data.conductor === true;
      this.chatView = data.chatView === true;
      const boardLink = document.getElementById('side-board-link');
      if (boardLink) boardLink.hidden = data.taskboardEnabled !== true;
      this.topicGeneration = data.topicGeneration;
      this.topicSource = data.topicSource;
      this.rooms = data.rooms;
      this.reconcileAnsweredActions(this.rooms);
      if (this._needsInitialPaneRestore) {
        this._needsInitialPaneRestore = false;
        this._applyInitialPanes();
      }
      for (const p of this.panes) {
        if (p.syncCommands) p.syncCommands();
        if (p.applyView) p.applyView();
        if (p.room && !p.sessionRef) p.sessionRef = this.roomRef(p.room);
      }
      if (this.syncChatAllToggle) this.syncChatAllToggle();
      if (Array.isArray(data.clients)) this.clients = data.clients;
      if (data.home !== undefined) this.home = data.home;
      if (Array.isArray(data.completed)) this.completed = data.completed;
      if (data.completedAck && typeof data.completedAck === 'object') this.completedAck = data.completedAck;
      this.checkAttentionSound();
      this.renderRooms();
      const pending = this.pendingResume;
      if (pending) {
        if (!pending.dlg.open || pending.sendBtn.onclick !== pending.resumeClick) this.pendingResume = null;
        else if (!pending.sendBtn.disabled && this.cases?.sections?.some(s => s.cases.some(c => c.id === pending.id && c.room))) {
          this.pendingResume = null;
          pending.resumeClick();
        }
      }
    } catch { /* keep the last list */ }
  },

  playChime() {
    if (!store.get('sound', true)) return;
    const now = Date.now();
    if (this._lastChimeAt && now - this._lastChimeAt < 5000) return;
    this._lastChimeAt = now;
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return;
      if (!this._audioCtx) this._audioCtx = new Ctx();
      const ctx = this._audioCtx;
      if (ctx.state === 'suspended') ctx.resume().catch(() => {});
      const t = ctx.currentTime;
      for (const [freq, dt, dur] of [[587.33, 0, 0.14], [880, 0.11, 0.18]]) {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(freq, t + dt);
        gain.gain.setValueAtTime(0.0001, t + dt);
        gain.gain.exponentialRampToValueAtTime(0.08, t + dt + 0.02);
        gain.gain.exponentialRampToValueAtTime(0.0001, t + dt + dur);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(t + dt);
        osc.stop(t + dt + dur + 0.02);
      }
    } catch { /* audio unavailable */ }
  },

  checkAttentionSound() {
    const states = new Map(this.rooms.map(r => [r.name, r.state]));
    const askIds = new Set(this.asks.map(a => a.id));
    if (this._prevRoomStates) {
      let chime = false;
      for (const [name, st] of states) {
        const prev = this._prevRoomStates.get(name);
        if (st === 'approval' && prev !== 'approval') chime = true;
        if (name === 'main' && prev === 'working' && st === 'input') chime = true;
      }
      for (const id of askIds) {
        if (!this._prevAskIds.has(id)) chime = true;
      }
      if (chime) this.playChime();
    }
    this._prevRoomStates = states;
    this._prevAskIds = askIds;
  },

  reloadPage() {
    location.reload();
  },

  askWaitShort(askedAt) {
    const ts = Date.parse(askedAt || '');
    const mins = Number.isFinite(ts) ? Math.max(0, Math.floor((Date.now() - ts) / 60000)) : 0;
    if (mins >= 60) {
      const h = Math.floor(mins / 60), m = mins % 60;
      return m ? `${h}h ${m}m` : `${h}h`;
    }
    return `${mins}m`;
  },

  askShortLabel(a) {
    const c = (a.case || '').trim();
    const q = (a.text || '').trim().replace(/(?:して)?(?:いただけ|もらえ)?ますか[？?]?$|[てで]?よいですか[？?]?$|ですか[？?]?$|ますか[？?]?$/u, '');
    if (!c) return q;
    if (!q || q.startsWith(c)) return q || c;
    return `${c}　${q}`;
  },

  inFlightAsks: new Set(),
  answeredActions: new Map(),
  askToast: null,
  askToastTimer: null,

  showAskToast(msg, isConsult = false) {
    this.askToast = { msg, isConsult };
    if (this.askToastTimer) clearTimeout(this.askToastTimer);
    this.askToastTimer = setTimeout(() => {
      this.askToast = null;
      this.askToastTimer = null;
      this.renderRemindView();
      }, 5000);
  },

  async decideAsk(a, decision) {
    if (!a || !a.id || !Object.hasOwn(ASK_DECISION_TOASTS, decision)) return;
    if (!this.inFlightAsks) this.inFlightAsks = new Set();
    if (this.inFlightAsks.has(a.id)) return;
    this.inFlightAsks.add(a.id);
    this.askError = '';
    this.renderRemindView();
    try {
      await post('api/asks/decide', { id: a.id, decision });
      this.asks = (this.asks || []).filter(item => item.id !== a.id);
      this.updateBadges();
      this.showAskToast(ASK_DECISION_TOASTS[decision], false);
    } catch (err) {
      this.askError = (err && err.message) || 'Failed to send reply';
    } finally {
      this.inFlightAsks.delete(a.id);
      this.renderRemindView();
      }
  },

  async openAsk(a) {
    if (!a || !a.id) return;
    if (!this.inFlightAsks) this.inFlightAsks = new Set();
    if (this.inFlightAsks.has(a.id)) return;
    this.askError = '';
    const rerender = () => { this.renderRemindView(); };
    const preTarget = a.room || a.from || 'main';
    if (false) {
      this.askError = `${roomDisplayName(preTarget)} is not open`;
      rerender();
      return;
    }
    this.inFlightAsks.add(a.id);
    rerender();
    const payload = { id: a.id };
    if (false) {
      payload.live_gk = Object.entries(this.gkSummary.states || {})
        .filter(([, st]) => st && st !== 'ended')
        .map(([n]) => n);
    }
    let res;
    try {
      res = await post('api/asks/open', payload);
    } catch (err) {
      this.askError = (err && err.message) || 'Could not open target room';
      return;
    } finally {
      this.inFlightAsks.delete(a.id);
      rerender();
    }
    const target = (res && res.room) || preTarget;
    if ((res && res.gk) || isGkRoomName(target)) {
      const g = null;
      if (!g) {
        this.askError = `${roomDisplayName(target)} is not open`;
        rerender();
        return;
      }
      this.openGk(g, this.targetPane());
    } else {
      this.openRoom(target, this.panes.some(p => p.room === target) ? null : this.targetPane(), (res && res.session_ref) || null);
    }
  },

  async talkAsk(a) {
    if (!a || !a.id) return;
    if (!this.inFlightAsks) this.inFlightAsks = new Set();
    if (this.inFlightAsks.has(a.id)) return;
    this.inFlightAsks.add(a.id);
    this.askError = '';
    this.renderRemindView();
    let res;
    try {
      res = await post('api/asks/talk', { id: a.id });
      a.talk_opened_at = a.talk_opened_at || new Date().toISOString();
      this.showAskToast(res && res.delivered ? 'Handed off to Talk' : 'Talk is busy; check once idle', true);
    } catch (err) {
      this.askError = (err && err.message) || 'Failed to hand off to Talk';
      return;
    } finally {
      this.inFlightAsks.delete(a.id);
      this.renderRemindView();
      }
    const target = (res && res.room) || 'main';
    this.openRoom(target, this.panes.some(p => p.room === target) ? null : this.targetPane(), (res && res.session_ref) || null);
  },

  isRemindQuestionAction(act) {
    if (!act || act.kind !== 'question') return false;
    if (act.name && !['AskUserQuestion', 'request_user_input_async', 'ask_question'].includes(act.name)) return false;
    const qs = Array.isArray(act.questions) ? act.questions : [];
    if (qs.length !== 1) return false;
    const q = qs[0] || {};
    if (q.multiSelect) return false;
    const opts = Array.isArray(q.options) ? q.options : [];
    return opts.length >= 2 && opts.length <= 4;
  },

  isRemindApprovalRoom(r) {
    if (!r) return false;
    const kind = r.pendingAction?.kind;
    return r.state === 'approval' || kind === 'permission_approval' || kind === 'plan_approval';
  },

  actionTimestamp(act) {
    if (!act) return 0;
    if (typeof act.ts === 'number' && Number.isFinite(act.ts)) return act.ts;
    if (typeof act.at === 'string' && act.at) {
      const ms = Date.parse(act.at);
      if (Number.isFinite(ms)) return ms / 1000;
    }
    return 0;
  },

  formatRemindTime(act) {
    const ts = this.actionTimestamp(act);
    if (!ts) return '';
    const d = new Date(ts * 1000);
    if (Number.isNaN(d.getTime())) return '';
    return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
  },

  markActionAnswered(roomName, actionId) {
    if (!this.answeredActions) this.answeredActions = new Map();
    this.answeredActions.set(roomName, { actionId: actionId || '', at: Date.now() });
  },

  isActionAnswered(roomName, act) {
    if (!this.answeredActions || !this.answeredActions.has(roomName)) return false;
    const mark = this.answeredActions.get(roomName);
    if (!act) return false;
    return !mark.actionId || mark.actionId === act.id;
  },

  reconcileAnsweredActions(rooms) {
    if (!this.answeredActions || !this.answeredActions.size) return;
    const byName = new Map((rooms || []).map(r => [r.name, r]));
    for (const [roomName, mark] of [...this.answeredActions.entries()]) {
      const r = byName.get(roomName);
      if (!r || !r.pendingAction || (mark.actionId && r.pendingAction.id !== mark.actionId)) {
        this.answeredActions.delete(roomName);
      }
    }
  },

  waitingRooms() {
    const list = this.rooms.filter(r => {
      if (!r.room || r.name === 'watch') return false;
      if (this.isActionAnswered(r.name, r.pendingAction)) return false;
      return this.isRemindQuestionAction(r.pendingAction) || this.isRemindApprovalRoom(r);
    });
    return list.sort((a, b) => {
      const qa = this.isRemindQuestionAction(a.pendingAction) ? 0 : 1;
      const qb = this.isRemindQuestionAction(b.pendingAction) ? 0 : 1;
      if (qa !== qb) return qa - qb;
      const ta = this.actionTimestamp(a.pendingAction);
      const tb = this.actionTimestamp(b.pendingAction);
      if (tb !== ta) return tb - ta;
      return String(a.name).localeCompare(String(b.name));
    });
  },

  isOpenAsk(ask) {
    if (!ask || ask.kind === 'proposal' || ask.kind === 'completion' || ask.kind === 'notice' || ask.next_action === 'none') {
      return false;
    }
    return true;
  },

  hasLiveAskBacking(ask) {
    // Keep every open ask visible in Remind even if its work room closed or exited;
    // server.py routes the answer to conductor when the originating room is gone.
    return this.isOpenAsk(ask);
  },

  liveAskRooms() {
    return new Set(
      (this.asks || [])
        .filter(a => this.isOpenAsk(a))
        .map(a => a.room || a.from)
        .filter(Boolean),
    );
  },

  isRowWorking(name, state, waitingSet = null, askRooms = null) {
    if (state !== 'working') return false;
    if (waitingSet && waitingSet.has(name)) return false;
    if (askRooms && askRooms.has(name)) return false;
    return true;
  },

  workingWorkRooms() {
    const waitingSet = new Set(this.waitingRooms().map(r => r.name));
    const askRooms = this.liveAskRooms();
    return (this.rooms || []).filter(r =>
      r && r.room && isPersonalWorkRoom(r.name) && this.isRowWorking(r.name, r.state, waitingSet, askRooms),
    );
  },

  remindSnapshot() {
    const raw = Array.isArray(this.asks) ? this.asks : [];
    const asks = raw.filter(a => this.hasLiveAskBacking(a));
    const proposals = raw.filter(a => a && a.kind === 'proposal');
    const notices = raw.filter(a => a && (a.kind === 'notice' || a.next_action === 'none'));
    const waitingRooms = this.waitingRooms();
    const actionCount = asks.length + waitingRooms.length;
    const proposalCount = proposals.length;
    const noticeCount = notices.length;
    return {
      asks,
      waitingRooms,
      proposals,
      notices,
      actionCount,
      proposalCount,
      noticeCount,
      total: actionCount + proposalCount + noticeCount,
    };
  },

  updateBadges(snapshot = null) {
    const workingCount = this.workingWorkRooms().length;
    const roomTab = document.getElementById('t-room');
    if (roomTab) {
      const label = workingCount > 0 ? `Rooms (${workingCount} running)` : 'Rooms';
      roomTab.title = label;
      roomTab.setAttribute('aria-label', label);
    }
    const roomBadge = document.getElementById('room-badge');
    if (roomBadge) {
      roomBadge.hidden = true;
      roomBadge.textContent = '';
    }
    const snap = snapshot || this.remindSnapshot();
    const remindBadge = document.getElementById('remind-badge');
    if (remindBadge) {
      remindBadge.hidden = false;
      remindBadge.textContent = String(snap.total);
      remindBadge.classList.toggle('has-items', snap.actionCount > 0);
      remindBadge.classList.toggle('proposal-only', snap.actionCount === 0 && snap.proposalCount > 0);
      remindBadge.classList.toggle('notice-only', snap.actionCount === 0 && snap.proposalCount === 0 && snap.noticeCount > 0);
    }
    const caseBadge = document.getElementById('case-badge');
    if (caseBadge) {
      caseBadge.hidden = true;
    }
    const projBadge = document.getElementById('project-badge');
    if (projBadge) {
      projBadge.hidden = true;
    }
  },



  // it waits in memory until that page has loaded and is dropped once sent.






  // A message that leaves a part out keeps that part from the last fresh one, so separate posts do not erase each other.

  // A stale or missing report reads as unknown, so the login button stays reachable.







  openMenu(pane) {
    const target = pane || this.active;
    if (!target) return;
    target.showMenu();
    this.setActive(target);
  },

  roomRef(name) {
    return this.rooms.find(r => r.name === name)?.session_ref || null;
  },

  openRoom(name, pane, sessionRef = null) {
    document.getElementById('app').classList.remove('drawer');
    const holder = this.panes.find(p => p.room === name);
    const latestRef = sessionRef || this.roomRef(name);
    if (holder) {
      if (latestRef && holder.sessionRef !== latestRef) holder.show(name, true, latestRef);
      this.setActive(holder);
      holder.focus();
      return;
    }
    const target = pane || this.active;
    target.show(name, true, latestRef);
    this.setActive(target);
    target.focus();
  },

  swapPanes(a, b) {
    if (!a || !b || a === b) return;
    const stateA = { room: a.room, gk: a.gk, page: a.page, menu: a.isMenuPane, ref: a.sessionRef };
    const stateB = { room: b.room, gk: b.gk, page: b.page, menu: b.isMenuPane, ref: b.sessionRef };
    const applyState = (pane, st) => {
      
      if (st.room) pane.show(st.room, true, st.ref || this.roomRef(st.room));
      else if (st.page) pane.showPage(st.page);
      else if (st.menu) pane.showMenu();
      else pane.clear();
    };
    applyState(a, stateB);
    applyState(b, stateA);
    this.setActive(a);
  },

  setReturnRoom(name) {
    this.returnRoom = name || null;
    const btn = document.getElementById('side-back-room');
    if (btn) {
      btn.hidden = !this.returnRoom;
      if (this.returnRoom) btn.title = `Back to ${roomDisplayName(this.returnRoom)}`;
    }
  },

  clearReturnRoom() {
    this.setReturnRoom(null);
  },

  jumpToRoomFromCard(roomName, preferTerm = false) {
    const prev = this.active?.room || null;
    if (prev && prev !== roomName) this.setReturnRoom(prev);
    const targetPane = this.panes.find(p => p.room === roomName) || this.menuTargetPane();
    this.openRoom(roomName, targetPane);
    const opened = this.panes.find(p => p.room === roomName);
    if (!opened) return;
    if (preferTerm && opened.setChatPref) {
      opened.setChatPref('term');
      opened.focus();
    } else if (opened.chat && opened.showingChat?.()) {
      opened.chat.input.focus({ preventScroll: true });
    } else {
      opened.focus();
    }
  },

  collectProjects() {
    const map = new Map();
    const ensure = name => {
      const key = (name || '').trim() || 'Other';
      if (!map.has(key)) map.set(key, { name: key, rooms: [], gk: [], cases: [] });
      return map.get(key);
    };
    for (const sec of (this.cases && Array.isArray(this.cases.sections)) ? this.cases.sections : []) {
      for (const c of Array.isArray(sec.cases) ? sec.cases : []) {
        const pName = c.parent_name || c.project || c.name;
        const entry = ensure(pName);
        entry.cases.push(c);
        for (const rn of itemRooms(c)) {
          if (!entry.rooms.includes(rn)) entry.rooms.push(rn);
        }
      }
    }
    for (const r of this.rooms || []) {
      if (!r.room || r.name === 'watch' || r.name === 'main' || r.name === 'conductor') continue;
      const cwdName = r.cwd ? r.cwd.split('/').filter(Boolean).pop() : '';
      const entry = ensure(r.project || cwdName || 'Local work');
      if (!entry.rooms.includes(r.name)) entry.rooms.push(r.name);
    }
    for (const g of this.gk || []) {
      if (GK_FIXED.includes(g.name)) continue;
      const entry = ensure('Remote');
      if (!entry.gk.includes(g.name)) entry.gk.push(g.name);
    }
    return [...map.values()].sort((a, b) => (b.rooms.length + b.gk.length) - (a.rooms.length + a.gk.length));
  },

  dotClassForSection(secId) {
    if (secId === 'active') return 'd g';
    if (secId === 'master') return 'd r';
    if (secId === 'waiting') return 'd y';
    return 'd';
  },

  async dismissAllByKind(kind) {
    const label = kind === 'notice' ? 'notices' : 'proposals';
    const count = (kind === 'notice' ? this.remindSnapshot().noticeCount : this.remindSnapshot().proposalCount);
    if (!count) return;
    if (kind === 'proposal') {
      const ok = await this.confirmAction({
        title: `Dismiss all ${count} proposal(s)?`,
        body: 'All open proposal cards will be dismissed from Remind.',
        okLabel: 'Dismiss all',
        cancelLabel: 'Cancel',
        danger: true,
      });
      if (!ok) return;
    }
    try {
      await post('api/asks/dismiss-all', { kind });
      this.asks = (this.asks || []).filter(a => (kind === 'notice' ? !(a.kind === 'notice' || a.next_action === 'none') : a.kind !== 'proposal'));
      this.askToast = { msg: kind === 'notice' ? 'Marked all notices as seen' : `Dismissed all ${label}`, isConsult: false };
      this._lastRenderSig = '';
      this.renderRemindView();
    } catch (err) {
      this.askError = err?.message || `Failed to clear ${label}`;
      this.renderRemindView();
    }
  },

  buildNoticeCard(a, inFlight) {
    const busy = inFlight.has(a.id);
    const card = el('article', 'ask-card ask-item kind-notice' + (busy ? ' is-busy' : ''));
    card.dataset.kind = 'notice';
    const meta = el('div', 'ask-meta');
    const caseWrap = el('span', 'ask-case');
    caseWrap.append(
      el('span', 'd'),
      el('span', 'ask-case-name', (a.case || '').trim() || 'Notice'),
      el('span', 'kind-pill notice', 'Notice'),
    );
    meta.append(caseWrap, el('span', 'ask-wait', this.askWaitShort(a.asked_at)));
    card.append(meta, el('p', 'ask-q', (a.text || '').trim()));
    if (a.detail && String(a.detail).trim()) {
      card.append(el('p', 'ask-detail', String(a.detail).trim()));
    }
    const artifact = String(a.artifact || '').trim();
    if (/^https:\/\//.test(artifact)) {
      const link = el('a', 'ask-artifact', `${(a.artifact_label || '').trim() || 'Open link'} ↗`);
      link.href = artifact;
      link.target = '_blank';
      link.rel = 'noopener';
      card.append(link);
    }
    const actions = el('div', 'ask-actions icon-mode');
    const seenBtn = iconButton(ICONS.check, 'Mark as seen', 'Mark as seen', 'btn-seen icon-action');
    seenBtn.disabled = busy;
    seenBtn.onclick = e => { e.stopPropagation(); return this.decideAsk(a, 'seen'); };
    actions.append(seenBtn);
    card.append(actions);
    return card;
  },

  buildAskCard(a, inFlight) {
    if (a && (a.kind === 'notice' || a.next_action === 'none')) return this.buildNoticeCard(a, inFlight);
    const busy = inFlight.has(a.id);
    const isProposal = a.kind === 'proposal';
    const card = el('article', 'ask-card ask-item' + (isProposal ? ' kind-proposal' : '') + (busy ? ' is-busy' : ''));
    card.dataset.kind = isProposal ? 'proposal' : 'ask';
    const meta = el('div', 'ask-meta');
    const caseWrap = el('span', 'ask-case');
    caseWrap.append(
      el('span', isProposal ? 'd p' : 'd r'),
      el('span', 'ask-case-name', (a.case || '').trim() || 'Ask'),
      el('span', 'kind-pill ' + (isProposal ? 'proposal' : 'ask'), isProposal ? 'Next step' : 'Reply needed'),
    );
    if (isProposal && a.talk_opened_at) caseWrap.append(el('span', 'kind-pill talk', 'In Talk'));
    meta.append(caseWrap, el('span', 'ask-wait', this.askWaitShort(a.asked_at)));
    card.append(meta, el('p', 'ask-q', (a.text || '').trim()));
    if (a.recommend && String(a.recommend).trim()) {
      card.append(el('p', 'ask-rec', String(a.recommend).trim()));
    }
    if (a.detail && String(a.detail).trim()) {
      card.append(el('p', 'ask-detail', String(a.detail).trim()));
    }
    const artifact = String(a.artifact || '').trim();
    if (isProposal && /^https:\/\//.test(artifact)) {
      const link = el('a', 'ask-artifact', `${(a.artifact_label || '').trim() || 'View artifact'} ↗`);
      link.href = artifact;
      link.target = '_blank';
      link.rel = 'noopener';
      card.append(link);
    }
    const ifYes = (a.if_yes || '').trim();
    const ifNo = (a.if_no || '').trim();
    if (!isProposal && (ifYes || ifNo)) {
      const prev = el('div', 'ask-previews');
      for (const [lbl, txt] of [['Yes', ifYes || 'Proceed'], ['No', ifNo || 'Skip']]) {
        const row = el('div', 'ask-preview-row');
        row.append(el('strong', '', lbl + ': '), el('span', '', txt));
        prev.append(row);
      }
      card.append(prev);
    }
    const actions = el('div', 'ask-actions icon-mode');
    const iconAction = (cls, paths, title, ariaLabel, onclick, shortLabel = '') => {
      const fullCls = shortLabel ? `${cls} has-label` : cls;
      const b = iconButton(paths, title, ariaLabel, fullCls);
      if (shortLabel) b.append(el('span', '', shortLabel));
      b.disabled = busy;
      b.onclick = e => { e.stopPropagation(); return onclick(e); };
      return b;
    };
    if (isProposal) {
      actions.append(
        iconAction('btn-yes icon-action', ICONS.play, 'Proceed with recommended', 'Proceed with recommended', () => this.decideAsk(a, 'approve_rec')),
        iconAction('btn-no icon-action', ICONS.close, 'Dismiss', 'Dismiss', () => this.decideAsk(a, 'dismiss')),
        iconAction('btn-consult icon-action btn-consult-icon', ICONS.consult, 'Discuss in Talk', 'Discuss in Talk', () => this.talkAsk(a)),
      );
    } else {
      const yesShort = String(a.yes_label || a.action_label || (a.irreversible ? 'Run' : '')).trim();
      const yesCls = (a.irreversible ? 'btn-danger-yes' : 'btn-yes') + ' icon-action';
      const yesTitle = yesShort ? `${yesShort}${a.irreversible ? ' (irreversible)' : ''}` : 'Yes';
      const yesAria = yesShort || 'Yes';
      actions.append(
        iconAction(yesCls, ICONS.check, yesTitle, yesAria, () => this.decideAsk(a, 'yes'), yesShort),
        iconAction('btn-no icon-action', ICONS.close, 'No', 'No', () => this.decideAsk(a, 'no')),
        iconAction('btn-consult icon-action btn-consult-icon', ICONS.consult, 'Discuss', 'Discuss', () => this.openAsk(a)),
      );
      card.onclick = () => this.openQuestionModal({ kind: 'ask', ask: a });
    }
    card.append(actions);
    return card;
  },

  renderRemindView() {
    const view = document.getElementById('v-remind');
    if (!view) return;
    const scrolled = view.scrollTop;
    const inFlight = this.inFlightAsks || new Set();
    view.textContent = '';
    if (this.askError) {
      const warn = el('div', 'warn ask-error', this.askError);
      warn.id = 'ask-error';
      view.appendChild(warn);
    }
    if (this.askToast && this.askToast.msg) {
      const toast = el('div', 'ask-toast' + (this.askToast.isConsult ? ' consult' : ''), this.askToast.msg);
      toast.id = 'ask-toast';
      view.appendChild(toast);
    }
    const snap = this.remindSnapshot();
    this.updateBadges(snap);
    const seenNotices = Array.isArray(this.seenNotices) ? this.seenNotices : [];
    if (!snap.total && !seenNotices.length) {
      view.appendChild(el('div', 'empty', 'Nothing waiting right now'));
      view.scrollTop = scrolled;
      return;
    }
    if (snap.actionCount > 0) {
      const grp = el('div', 'grp');
      grp.appendChild(el('span', '', `Needs reply (${snap.actionCount})`));
      view.appendChild(grp);
      for (const r of snap.waitingRooms) {
        const act = r.pendingAction;
        const isQ = this.isRemindQuestionAction(act);
        const card = el('div', 'remind-card remind-compact');
        const row = el('div', 'remind-row');
        const dot = el('span', 'd r');
        const displayName = roomDisplayName(r.name);
        const nameEl = el('span', 'remind-room-name', displayName);
        const expBtn = iconButton(ICONS.chevronRight, 'Toggle details', 'Toggle details', 'remind-exp');
        const jumpBtn = isQ
          ? iconButton(ICONS.chat, 'Open room chat', 'Open room chat', 'remind-jump')
          : iconButton(ICONS.term, 'Open in terminal', 'Open in terminal', 'remind-jump');
        const detail = el('div', 'remind-detail');
        detail.hidden = true;
        const metaLine = el('div', 'remind-detail-meta');
        const labelText = [displayName, roomDetail(r.name, r.label)].filter(Boolean).join(' · ');
        const timeText = this.formatRemindTime(act);
        const q = isQ ? (act.questions?.[0] || {}) : null;
        const opts = q && Array.isArray(q.options) ? q.options : [];
        const isYesNo = opts.length === 2 && /^(yes)$/i.test((opts[0]?.label || '').trim()) && /^(no)$/i.test((opts[1]?.label || '').trim());
        const choiceLabel = isQ
          ? (isYesNo ? 'Yes / No' : `${opts.length} choices`)
          : (act?.kind === 'plan_approval' ? 'Plan approval' : (act?.tool ? `Approval · ${act.tool}` : 'Approval needed'));
        metaLine.append(el('span', 'remind-detail-name', labelText));
        if (timeText) metaLine.append(el('span', 'remind-detail-time', timeText));
        metaLine.append(el('span', 'remind-detail-kind', choiceLabel));
        const qBody = el('div', 'remind-detail-q', isQ ? (q.question || '') : (act?.summary || choiceLabel));
        detail.append(metaLine, qBody);

        expBtn.onclick = e => {
          e.stopPropagation();
          detail.hidden = !detail.hidden;
          const svg = expBtn.querySelector('svg');
          if (svg) svg.innerHTML = detail.hidden ? ICONS.chevronRight : ICONS.chevronDown;
        };
        jumpBtn.onclick = e => {
          e.stopPropagation();
          this.jumpToRoomFromCard(r.name, !isQ);
        };
        row.append(dot, nameEl, expBtn, jumpBtn);
        card.append(row, detail);
        card.onclick = () => {
          if (isQ) this.openQuestionModal({ kind: 'room_action', room: r, action: act });
          else this.jumpToRoomFromCard(r.name, true);
        };
        view.appendChild(card);
      }
      if (snap.asks.length) {
        const stack = el('div', 'ask-stack');
        for (const a of snap.asks) stack.appendChild(this.buildAskCard(a, inFlight));
        view.appendChild(stack);
      }
    }
    if (snap.proposalCount > 0) {
      const grp = el('div', 'grp');
      grp.appendChild(el('span', '', `Next steps (${snap.proposalCount})`));
      if (snap.proposalCount > 1) {
        const clr = el('button', 'remind-sec-action', 'Dismiss all');
        clr.type = 'button';
        clr.onclick = () => this.dismissAllByKind('proposal');
        grp.appendChild(clr);
      }
      view.appendChild(grp);
      const stack = el('div', 'ask-stack');
      for (const a of snap.proposals) stack.appendChild(this.buildAskCard(a, inFlight));
      view.appendChild(stack);
    }
    if (snap.noticeCount > 0) {
      const grp = el('div', 'grp');
      grp.appendChild(el('span', '', `Notices (${snap.noticeCount})`));
      if (snap.noticeCount > 1) {
        const clr = el('button', 'remind-sec-action', 'Mark all seen');
        clr.type = 'button';
        clr.onclick = () => this.dismissAllByKind('notice');
        grp.appendChild(clr);
      }
      view.appendChild(grp);
      const stack = el('div', 'ask-stack notice-stack');
      for (const a of snap.notices) stack.appendChild(this.buildNoticeCard(a, inFlight));
      view.appendChild(stack);
    }
    if (seenNotices.length > 0) {
      const grp = el('div', 'grp seen-notices-grp');
      const expanded = Boolean(store.get('seenNoticesExpanded', false));
      const toggle = document.createElement('button');
      toggle.type = 'button';
      toggle.className = 'seen-notices-toggle';
      toggle.setAttribute('aria-expanded', String(expanded));
      toggle.textContent = `${expanded ? '▾' : '▸'} Recent seen notices (${seenNotices.length})`;
      toggle.onclick = () => {
        store.set('seenNoticesExpanded', !expanded);
        this.renderRemindView();
      };
      grp.appendChild(toggle);
      view.appendChild(grp);
      if (expanded) {
        const list = el('div', 'seen-notice-list');
        for (const n of seenNotices.slice().reverse()) {
          const item = el('div', 'seen-notice-row');
          const summary = el('div', 'seen-notice-line', n.case || n.text || 'Notice');
          const detail = el('div', 'seen-notice-detail', n.text || '');
          detail.hidden = true;
          item.onclick = () => { detail.hidden = !detail.hidden; };
          item.append(summary);
          if (n.text && n.text !== n.case) item.append(detail);
          list.appendChild(item);
        }
        view.appendChild(list);
      }
    }
    view.scrollTop = scrolled;
  },



  openQuestionModal(item) {
    const dlg = document.getElementById('question-dialog');
    if (!dlg || typeof dlg.showModal !== 'function') return;
    const metaEl = document.getElementById('q-dlg-meta');
    const titleEl = document.getElementById('q-dlg-title');
    const ctxSec = document.getElementById('q-dlg-context-sec');
    const ctxEl = document.getElementById('q-dlg-context');
    const detSec = document.getElementById('q-dlg-detail-sec');
    const detEl = document.getElementById('q-dlg-detail');
    const choicesEl = document.getElementById('q-dlg-choices');
    const freeInput = document.getElementById('q-dlg-free');
    const freeSend = document.getElementById('q-dlg-free-send');
    const laterBtn = document.getElementById('q-dlg-later');
    const closeBtn = document.getElementById('q-dlg-close');
    const roomBtn = document.getElementById('q-dlg-room');
    metaEl.textContent = '';
    choicesEl.textContent = '';
    freeInput.value = '';
    const close = () => { if (dlg.open) dlg.close(); };
    closeBtn.onclick = close;
    laterBtn.onclick = close;

    if (item.kind === 'room_action') {
      const r = item.room;
      const act = item.action;
      const q = (act.questions || [])[0] || {};
      metaEl.append(el('span', 'pill-mini pill-proj', 'Local'), el('span', '', roomDisplayName(r.name)));
      titleEl.textContent = q.question || 'Please answer the question';
      ctxSec.hidden = true;
      const mdContext = (act.context || act.detail || act.summary || '').trim();
      detSec.hidden = !mdContext;
      detEl.textContent = '';
      if (mdContext) {
        if (typeof renderMarkdown === 'function') renderMarkdown(detEl, mdContext);
        else detEl.textContent = mdContext;
      }
      const submitRoomReply = async (payload) => {
        const controls = [...choicesEl.querySelectorAll('button'), freeInput, freeSend];
        for (const c of controls) c.disabled = true;
        const prevErr = choicesEl.querySelector('.q-dlg-error');
        if (prevErr) prevErr.remove();
        try {
          await post('api/chat/respond', payload);
          this.markActionAnswered(r.name, act.id);
          close();
          this.updateBadges();
          this.renderRemindView();
          this.refresh();
        } catch (err) {
          for (const c of controls) c.disabled = false;
          const errEl = el('div', 'q-dlg-error muted', err?.message || 'Failed to send response');
          choicesEl.appendChild(errEl);
        }
      };
      const opts = Array.isArray(q.options) ? q.options : [];
      opts.forEach((opt, idx) => {
        const label = opt.label || '';
        const isRec = /推奨|おすすめ|recommended/i.test(label) || /推奨|おすすめ|recommended/i.test(opt.description || '');
        const btn = el('button', 'q-choice-btn' + (isRec ? ' rec' : ''));
        btn.type = 'button';
        const left = el('span', 'q-choice-main');
        if (isRec) left.append(svgIcon(ICONS.star, 'q-rec-star'));
        left.append(el('span', '', `${idx + 1}. ${label}${opt.description ? ` — ${opt.description}` : ''}`));
        btn.append(left);
        if (isRec) btn.append(el('span', 'pill-mini pill-next', 'Recommended'));
        btn.onclick = () => submitRoomReply({ room: r.name, session_ref: r.session_ref, action_id: act.id, choice: String(idx + 1) });
        choicesEl.appendChild(btn);
      });
      freeSend.onclick = () => {
        const text = freeInput.value.trim();
        if (!text) return;
        submitRoomReply({ room: r.name, session_ref: r.session_ref, action_id: act.id, choice: 'custom', text });
      };
      roomBtn.hidden = false;
      roomBtn.onclick = () => { close(); this.jumpToRoomFromCard(r.name, false); };
    } else if (item.kind === 'ask') {
      const a = item.ask;
      metaEl.append(
        
        el('span', '', (a.case || a.from || '').trim()),
      );
      titleEl.textContent = (a.text || '').trim();
      ctxSec.hidden = !(a.recommend && String(a.recommend).trim());
      if (!ctxSec.hidden) ctxEl.textContent = String(a.recommend).trim();
      const detBody = a.detail && String(a.detail).trim() ? String(a.detail).trim() : '';
      detSec.hidden = !detBody;
      detEl.textContent = '';
      if (detBody) {
        if (typeof renderMarkdown === 'function') renderMarkdown(detEl, detBody);
        else detEl.textContent = detBody;
      }
      const yesBtn = el('button', 'q-choice-btn rec');
      yesBtn.type = 'button';
      const yesLeft = el('span', 'q-choice-main');
      yesLeft.append(svgIcon(ICONS.star, 'q-rec-star'), el('span', '', `Yes${a.if_yes ? ` — ${a.if_yes}` : ''}`));
      yesBtn.append(yesLeft, el('span', 'pill-mini pill-next', 'Recommended'));
      yesBtn.onclick = () => { close(); this.decideAsk(a, 'yes'); };
      const noBtn = el('button', 'q-choice-btn');
      noBtn.type = 'button';
      noBtn.append(el('span', '', `No${a.if_no ? ` — ${a.if_no}` : ''}`));
      noBtn.onclick = () => { close(); this.decideAsk(a, 'no'); };
      choicesEl.append(yesBtn, noBtn);
      freeSend.onclick = () => {
        const text = freeInput.value.trim();
        if (!text) return;
        close();
        this.openAsk(a, text);
      };
      const targetRoom = a.room || '';
      roomBtn.hidden = !targetRoom;
      if (targetRoom) roomBtn.onclick = () => { close(); this.jumpToRoomFromCard(targetRoom, false); };
    }
    dlg.showModal();
  },

  unreadCompleted(side) {
    const items = side === 'conductor' ? (this.completed || []) : [];
    const ack = (this.completedAck && this.completedAck[side]) || { ts: '', ids: [] };
    const ackTs = ack.ts || '';
    const ackIds = new Set(Array.isArray(ack.ids) ? ack.ids : []);
    return items.filter(item => item && item.ts && (item.ts > ackTs || (item.ts === ackTs && !ackIds.has(item.id))));
  },

  hasActiveWorkRooms(side) {
    if (side === 'conductor') return this.rooms.some(r => r.room && isPersonalWorkRoom(r.name));
    return this.gk.some(g => isGkWorkRoomName(g.name));
  },

  visibleDoneItems(side) {
    if (this.hasActiveWorkRooms(side)) return [];
    return this.unreadCompleted(side);
  },

  formatDoneTime(ts) {
    const ms = Date.parse(ts);
    if (Number.isFinite(ms)) return new Date(ms).toLocaleTimeString('ja-JP', { hour: '2-digit', minute: '2-digit' });
    return String(ts || '').slice(11, 16);
  },

  ensureDonePopover() {
    let pop = document.getElementById('done-popover');
    if (pop) return pop;
    pop = el('div', 'done-popover');
    pop.id = 'done-popover';
    pop.hidden = true;
    pop.setAttribute('role', 'dialog');
    pop.setAttribute('aria-label', 'Completed tasks');
    pop.onclick = e => e.stopPropagation();
    pop.onmouseenter = () => {
      if (this._doneHoverTimer) { clearTimeout(this._doneHoverTimer); this._doneHoverTimer = null; }
    };
    pop.onmouseleave = () => this.scheduleHideDonePopover();
    if (!this._doneOutsideBound && typeof document !== 'undefined' && document.addEventListener) {
      this._doneOutsideBound = true;
      document.addEventListener('click', e => {
        if (!this.donePopover) return;
        const t = e.target;
        if (t && t.closest && (t.closest('#done-popover') || t.closest('.done-badge'))) return;
        this.hideDonePopover(true);
      });
    }
    document.body.appendChild(pop);
    return pop;
  },

  scheduleHideDonePopover() {
    if (this._doneHoverTimer) clearTimeout(this._doneHoverTimer);
    this._doneHoverTimer = setTimeout(() => {
      this._doneHoverTimer = null;
      this.hideDonePopover(false);
    }, 180);
  },

  hideDonePopover(force = false) {
    if (!this.donePopover) return;
    if (!force && this.donePopover.pinned) return;
    const pop = document.getElementById('done-popover');
    if (pop) pop.hidden = true;
    this.donePopover = null;
  },

  positionDonePopover(pop, anchorEl) {
    const rect = anchorEl.getBoundingClientRect ? anchorEl.getBoundingClientRect() : { left: 16, right: 40, top: 100, bottom: 120 };
    const vw = typeof window !== 'undefined' && window.innerWidth ? window.innerWidth : 1024;
    const vh = typeof window !== 'undefined' && window.innerHeight ? window.innerHeight : 768;
    const popW = pop.offsetWidth || 260;
    const popH = pop.offsetHeight || 160;
    let left = rect.right + 8;
    let top = rect.top;
    if (left + popW > vw - 8) {
      left = Math.max(8, Math.min(rect.right - popW, vw - popW - 8));
      top = rect.bottom + 6;
      if (top + popH > vh - 8) top = Math.max(8, rect.top - popH - 6);
    } else if (top + popH > vh - 8) {
      top = Math.max(8, vh - popH - 8);
    }
    pop.style.left = `${Math.round(left)}px`;
    pop.style.top = `${Math.round(top)}px`;
  },

  showDonePopover(side, anchorEl, { pinned = false } = {}) {
    if (this._doneHoverTimer) { clearTimeout(this._doneHoverTimer); this._doneHoverTimer = null; }
    const items = this.visibleDoneItems(side);
    if (!items.length) {
      this.hideDonePopover(true);
      return;
    }
    const pop = this.ensureDonePopover();
    pop.textContent = '';
    const head = el('div', 'done-pop-head');
    head.appendChild(el('span', 'done-pop-title-hdr', `Completed (${items.length})`));
    const shownItems = items.map(x => ({ ...x }));
    const ackBtn = iconButton(ICONS.check, 'Mark as read', 'Mark as read', 'icon-btn done-pop-ack');
    ackBtn.onclick = e => { e.stopPropagation(); return this.ackCompleted(side, shownItems); };
    head.appendChild(ackBtn);
    pop.appendChild(head);
    const list = el('ul', 'done-pop-list');
    for (const item of items) {
      const li = el('li', 'done-pop-item');
      li.appendChild(el('span', 'done-pop-time', this.formatDoneTime(item.ts)));
      li.appendChild(el('span', 'done-pop-text', item.title));
      list.appendChild(li);
    }
    pop.appendChild(list);
    pop.hidden = false;
    this.positionDonePopover(pop, anchorEl);
    this.donePopover = { side, anchor: anchorEl, pinned: pinned || Boolean(this.donePopover && this.donePopover.side === side && this.donePopover.pinned) };
  },

  async ackCompleted(side, shownItems = null) {
    const items = Array.isArray(shownItems) ? shownItems : this.unreadCompleted(side);
    if (!items.length) {
      this.hideDonePopover(true);
      return;
    }
    const latestTs = items.reduce((m, x) => (x.ts > m ? x.ts : m), '');
    const ids = items.filter(x => x.ts === latestTs).map(x => x.id);
    this.completedAck = { ...this.completedAck, [side]: { ts: latestTs, ids } };
    this.hideDonePopover(true);
    this.renderRooms();
    try {
      const res = await post('api/completed-ack', { side, ts: latestTs, ids });
      if (res && res.ack) this.completedAck = res.ack;
    } catch { /* keep optimistic ack; next poll reconciles */ }
  },

  makeDoneBadge(side) {
    const items = this.visibleDoneItems(side);
    if (!items.length) return null;
    const label = items.length === 1 ? '✓' : `✓ ${items.length}`;
    const badge = el('button', 'done-badge', label);
    badge.type = 'button';
    badge.dataset.doneSide = side;
    badge.title = `${items.length} completed task(s)`;
    badge.setAttribute('aria-label', `${items.length} completed task(s)`);
    badge.onclick = e => {
      e.stopPropagation();
      e.preventDefault();
      if (this.donePopover && this.donePopover.side === side && this.donePopover.pinned) {
        this.hideDonePopover(true);
      } else {
        this.showDonePopover(side, badge, { pinned: true });
      }
    };
    badge.onmouseenter = () => {
      if (!this.donePopover || !this.donePopover.pinned || this.donePopover.side !== side) {
        this.showDonePopover(side, badge, { pinned: false });
      }
    };
    badge.onmouseleave = () => {
      if (badge.isConnected === false) return;
      this.scheduleHideDonePopover();
    };
    return badge;
  },

  _foldedParentsKey: 'roomdeck:foldedParents',

  isParentFolded(parentName) {
    if (!this._foldedParents) {
      this._foldedParents = {};
      try {
        const saved = JSON.parse(localStorage.getItem(this._foldedParentsKey) || '{}');
        if (saved && typeof saved === 'object') this._foldedParents = saved;
      } catch { /* ignore storage errors */ }
    }
    if (parentName in this._foldedParents) return Boolean(this._foldedParents[parentName]);
    // Fold work rooms under conductor by default; keep manual single-room mode expanded by default.
    return parentName === 'conductor';
  },

  toggleParentFold(parentName) {
    const next = !this.isParentFolded(parentName);
    this._foldedParents[parentName] = next;
    try { localStorage.setItem(this._foldedParentsKey, JSON.stringify(this._foldedParents)); } catch { /* ignore */ }
    this._lastRenderSig = '';
    this.renderRooms();
  },

  renderRoomView(shown, byName) {
    const view = document.getElementById('v-room');
    if (!view) return;
    const scrolled = view.scrollTop;
    view.textContent = '';
    const askRooms = this.liveAskRooms();
    const caseMasterRooms = new Set();
    const caseWaitingRooms = new Set();
    for (const sec of (this.cases && Array.isArray(this.cases.sections)) ? this.cases.sections : []) {
      for (const c of Array.isArray(sec.cases) ? sec.cases : []) {
        const rs = itemRooms(c);
        if (sec.id === 'master') for (const rn of rs) caseMasterRooms.add(rn);
        else if (sec.id === 'waiting') for (const rn of rs) caseWaitingRooms.add(rn);
      }
    }
    const classifyRoomGroup = (name, state, noteText, pending = false) => {
      if (this.isRowWorking(name, state, pending ? new Set([name]) : null, askRooms)) return 'working';
      if (state === 'approval' || pending || askRooms.has(name) || caseMasterRooms.has(name)) return 'master';
      if (state === 'waiting' || caseWaitingRooms.has(name)) return 'waiting';
      return 'next';
    };
    const ROOM_GROUPS = [
      { id: 'master', title: 'Needs reply', dot: 'd r' },
      { id: 'working', title: 'Working', dot: 'd g' },
      { id: 'waiting', title: 'Waiting', dot: 'd y' },
      { id: 'next', title: 'Idle', dot: 'd' },
    ];
    const rowButton = (paths, cls, title, action) => {
      const button = iconButton(paths, title, title, `icon-btn ${cls}`);
      button.onclick = e => { e.stopPropagation(); return action(); };
      return button;
    };
    const makeRoomRow = (name, label, dotCls, stateText, isShown, onClick, opts = {}) => {
      const { isPrivate = true, alertText = '', isWaiting = false, isChild = false, isStopped = false } = opts;
      const item = el('div', 'item'
        + (isPrivate ? ' room-row' : '')
        + (isShown ? ' shown' : '')
        + (isChild ? ' child-room' : '')
        + (isStopped ? ' is-stopped' : ''));
      const detail = roomDetail(name, label);
      const labelText = [roomDisplayName(name), detail].filter(Boolean).join(' ');
      if (name === 'main') item.title = 'Talk';
      const dot = el('span', `${dotCls} status-icon`);
      const rowStatus = dotCls.includes(' r') ? 'approval'
        : dotCls.includes(' y') ? 'waiting'
        : dotCls.includes(' g') ? (stateText === 'Working' ? 'working' : 'active')
        : (stateText === 'Stopped' ? 'ended' : 'idle');
      setStatusIcon(dot, rowStatus, stateText);
      item.append(dot, el('span', isPrivate ? 'n head' : 'n', labelText));
      if (isWaiting) item.append(el('span', 'pill-mini pill-wait', 'Reply'));
      if (alertText) item.append(el('span', 'alert', alertText));
      if (isShown) {
        item.appendChild(rowButton(ICONS.close, 'row-hide', `Hide ${name} pane`, () => {
          const pane = this.panes.find(p => (isPrivate ? p.room : p.gk) === name);
          if (pane) this.removePane(pane);
        }));
      }
      if (isPrivate && isPersonalWorkRoom(name)) {
        const button = rowButton(ICONS.power, 'row-close', `Close ${name}`, async () => {
          try {
            await this.closePersonalRoom(name, byName[name].session_ref);
          } catch (err) { alert(err.message); }
        });
        button.disabled = !byName[name]?.session_ref;
        item.appendChild(button);
      }
      item.onclick = onClick;
      return item;
    };
    const orderRooms = (items, metaOf) => {
      const grouped = { master: [], working: [], waiting: [], next: [] };
      for (const item of items) {
        const meta = metaOf(item);
        const hint = this.conductor ? '' : meta.note;
        const gid = classifyRoomGroup(meta.name, meta.state, hint, Boolean(meta.pending));
        grouped[gid].push({ item, note: meta.note, grpId: gid });
      }
      return ROOM_GROUPS.flatMap(grp => grouped[grp.id].map(entry => ({ entry, grp })));
    };
    const renderedDoneBadges = {};
    const workingCount = this.workingWorkRooms().length;
    const localHdr = el('div', 'grp machine-hdr local-hdr');
    localHdr.id = 'local-machine-hdr';
    appendLocalHeader(localHdr, workingCount);
    view.appendChild(localHdr);

    const residents = this.conductor ? ['main', 'conductor'] : ['main', 'watch'];
    const workRooms = this.rooms.filter(r => r.room && !residents.includes(r.name) && r.name !== 'watch');
    const waitingSet = new Set(this.waitingRooms().map(r => r.name));
    const orderedWork = orderRooms(
      workRooms,
      r => ({ name: r.name, state: r.state, pending: waitingSet.has(r.name), note: r.label || (!this.conductor && r.summary) || '' }),
    );
    const parentRole = this.conductor ? 'conductor' : 'main';
    const isFolded = workRooms.length > 0 && this.isParentFolded(parentRole);
    const attentionChildren = orderedWork.filter(({ entry, grp }) => grp.id === 'master' || entry.item.state === 'approval' || waitingSet.has(entry.item.name));

    for (const role of residents) {
      const fixed = byName[role];
      const isMain = role === 'main';
      const row = fixed ? makeRoomRow(
        fixed.name,
        fixed.label || (!this.conductor && fixed.summary) || '',
        isMain ? 'd g' : 'd',
        role === 'conductor' ? 'Conductor' : isMain ? (this.conductor ? 'Talk' : 'Active') : 'Watch',
        shown.has(fixed.name),
        () => this.openRoom(fixed.name, this.menuTargetPane()),
      ) : makeRoomRow(role, 'Start', 'd', 'Stopped', false, () => this.confirmOpenRoom(role), { isStopped: true });
      if (role === parentRole && workRooms.length > 0) {
        if (isFolded && attentionChildren.length > 0) {
          const look = el('button', 'fold-look');
          look.type = 'button';
          look.title = `${attentionChildren.length} work room(s) need attention`;
          look.setAttribute('aria-label', `${attentionChildren.length} work room(s) need attention`);
          look.innerHTML = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS.alert}</svg><span>${attentionChildren.length}</span>`;
          look.onclick = e => {
            e.stopPropagation();
            this.openRoom(attentionChildren[0].entry.item.name, this.menuTargetPane());
          };
          row.insertBefore(look, row.querySelector('.row-hide'));
        }
        const toggle = el('button', 'fold-toggle');
        toggle.type = 'button';
        toggle.setAttribute('aria-expanded', isFolded ? 'false' : 'true');
        toggle.title = isFolded ? `Show ${workRooms.length} work room(s)` : `Fold ${workRooms.length} work room(s)`;
        toggle.setAttribute('aria-label', toggle.title);
        toggle.innerHTML = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS.rooms}</svg><span>${workRooms.length}</span>`;
        toggle.onclick = e => {
          e.stopPropagation();
          this.toggleParentFold(parentRole);
        };
        row.insertBefore(toggle, row.querySelector('.row-hide'));
      }
      if (isMain) {
        row.appendChild(rowButton(ICONS.plus, 'grp-add', 'Open new work room', () => this.newRoom(null, true)));
      } else if (role === 'conductor') {
        const badge = this.makeDoneBadge('conductor');
        if (badge) {
          renderedDoneBadges.conductor = badge;
          row.insertBefore(badge, row.querySelector('.row-hide'));
        }
      }
      view.appendChild(row);
      if (role === parentRole) {
        const isAttentionRoom = ({ entry, grp }) => {
          const r = entry.item;
          return (
            this.isRowWorking(r.name, r.state, waitingSet, askRooms)
            || grp.id === 'master'
            || grp.id === 'waiting'
            || r.state === 'approval'
            || waitingSet.has(r.name)
            || shown.has(r.name)
            || r.state === 'failed'
            || r.state === 'crashed'
          );
        };
        const visibleChildren = isFolded
          ? orderedWork.filter(isAttentionRoom)
          : orderedWork;
        for (const { entry: { item: r, note }, grp } of visibleChildren) {
          view.appendChild(makeRoomRow(
            r.name,
            note,
            grp.dot,
            grp.title,
            shown.has(r.name),
            () => this.openRoom(r.name, this.menuTargetPane()),
            {
              isPrivate: true,
              isChild: this.conductor,
              isWaiting: grp.id === 'master' || r.state === 'approval' || waitingSet.has(r.name),
            },
          ));
        }
      }
    }
    view.scrollTop = scrolled;
    if (this.donePopover) {
      const nextAnchor = renderedDoneBadges[this.donePopover.side];
      if (!nextAnchor || this.visibleDoneItems(this.donePopover.side).length === 0) {
        this.hideDonePopover(true);
      } else {
        this.donePopover.anchor = nextAnchor;
        const pop = document.getElementById('done-popover');
        if (pop) this.positionDonePopover(pop, nextAnchor);
      }
    }
  },






  renderRooms() {
    this.updateBadges();
    const paneSig = this.panes.map(p => `${p.room || ''}|${p.gk || ''}|${p.page || ''}|${p.isMenuPane ? 1 : 0}|${p.chat?.cli || ''}|${p.chat?.pendingAction?.id || ''}`).join(';');
    const renderSig = JSON.stringify([
      this.rooms,
      this.asks,
      this.seenNotices || [],
      this._casesHash || '',
      this._asksHash || '',
      this.gk,
      this.completed,
      this.completedAck,
      paneSig,
      this.sideTab,
    ]);
    if (renderSig === this._lastRenderSig) return;
    this._lastRenderSig = renderSig;
    const side = document.getElementById('side');
    const sideScrolled = side ? side.scrollTop : 0;
    const shown = new Set(this.panes.map(p => p.room));
    const byName = Object.fromEntries(this.rooms.map(r => [r.name, r]));
    this._dirtyTabs = new Set(SIDE_TABS);
    this._dirtyTabs.delete(this.sideTab);
    if (this.sideTab === 'remind') this.renderRemindView();
    else if (this.sideTab === 'room') this.renderRoomView(shown, byName);
    if (side && sideScrolled) side.scrollTop = sideScrolled;
    for (const p of this.panes) {
      p.select.textContent = '';
      if (!p.room && !p.gk && !p.page && !p.isMenuPane) { const o = el('option', '', '—'); o.value = ''; p.select.appendChild(o); }
      const menuOpt = el('option', '', 'Menu');
      menuOpt.value = MENU_OPTION;
      p.select.appendChild(menuOpt);
      for (const r of this.rooms) {
        const o = el('option', '', [roomDisplayName(r.name), roomDetail(r.name, r.label)].filter(Boolean).join(' '));
        o.value = r.name;
        p.select.appendChild(o);
      }
      if (p.room) { const o = el('option', '', 'Rename…'); o.value = RENAME; p.select.appendChild(o); }
      if (p.page) { const o = el('option', '', this.reportPage(p.page)?.title || p.page); o.value = ''; p.select.appendChild(o); }
      p.select.value = p.isMenuPane ? MENU_OPTION : p.room || (p.gk ? GK_OPTION + p.gk : '');
      const rowData = p.room ? byName[p.room] : null;
      const state = rowData ? rowData.state : '';
      const activeAction = rowData?.pendingAction || p.chat?.pendingAction || null;
      const dotState = activeAction ? 'approval' : state;
      p.stateDot.className = dotState ? `dot state-dot status-icon on state-${dotState}` : 'dot state-dot status-icon';
      p.stateDot.hidden = !dotState || p.isMenuPane;
      const cliRaw = p.chat?.cli || rowData?.cli || rowData?.client || '';
      const cliLabel = { claude: 'Claude', codex: 'GPT', agy: 'Antigravity', grok: 'Grok' }[cliRaw] || '';
      if (p.cliBadge) {
        p.cliBadge.textContent = cliLabel;
        p.cliBadge.hidden = !cliLabel || p.isMenuPane;
      }
      let badgeText = STATE_BADGE_TEXT[state] || '';
      let badgeCls = STATE_BADGE_CLASS[state] || '';
      if (activeAction) {
        badgeText = activeAction.kind === 'question' ? 'Question pending' : 'Approval needed';
        badgeCls = 'is-approval';
      }
      if (dotState && !p.isMenuPane) {
        setStatusIcon(p.stateDot, dotState, badgeText);
      } else {
        p.stateDot.dataset.status = '';
        p.stateDot.dataset.statusIcon = '';
        p.stateDot.innerHTML = '';
        p.stateDot.title = '';
        p.stateDot.removeAttribute?.('title');
        p.stateDot.removeAttribute?.('aria-label');
      }
      if (p.stateBadge) {
        p.stateBadge.textContent = '';
        p.stateBadge.className = 'state-badge';
        p.stateBadge.hidden = true;
      }
      if (p.chat) {
        if (rowData && 'pendingAction' in rowData && !p.chat.pendingAction && rowData.pendingAction) {
          p.chat.setPendingAction(rowData.pendingAction);
        }
        p.chat.setNeedsTerminal(state === 'approval');
        p.chat.setRoomState?.(state || '');
      }
      if (!p.room && !p.gk && !p.page && !p.isMenuPane) p.renderChooser();
    }
  },




  formatDateJp(due) {
    if (!due || !/^\d{4}-\d{2}-\d{2}$/.test(due)) return 'Unset';
    return due;
  },




  async closePersonalRoom(name, sessionRef) {
    if (!isPersonalWorkRoom(name) || !sessionRef) return;
    const pane = this.panes.find(p => p.room === name);
    const row = Array.isArray(this.rooms) ? this.rooms.find(r => r.name === name) : null;
    const cliNames = { agy: 'Antigravity', claude: 'Claude', codex: 'GPT', gemini: 'Gemini', grok: 'Grok', shell: 'Shell' };
    const cliRaw = pane?.chat?.cli || row?.client || '';
    const cliBase = cliRaw.split(':')[0];
    const cliLabel = cliNames[cliBase] || cliRaw;
    const exited = row?.state === 'shell' || cliBase === 'shell';
    if (!exited) {
      const target = cliLabel ? `${name} (${cliLabel})` : name;
      const msg = pane?.chat?.openTurn
        ? `${target} is currently working. Close it without a handover?`
        : `Close ${target}? This ends the session.`;
      if (!confirm(msg)) return;
    }
    await post('api/close', { room: name, session_ref: sessionRef, id: this.roomId(name) });
    for (const p of this.panes.filter(p => p.room === name && p.sessionRef === sessionRef)) {
      this.removePane(p);
    }
    await this.refresh();
  },




  confirmAction({ title, body, okLabel = 'Confirm', cancelLabel = 'Cancel', danger = false }) {
    const dlg = document.getElementById('confirm-dialog');
    const titleEl = document.getElementById('confirm-dlg-title');
    const bodyEl = document.getElementById('confirm-dlg-body');
    const okBtn = document.getElementById('confirm-dlg-ok');
    const cancelBtn = document.getElementById('confirm-dlg-cancel');
    if (!dlg || !titleEl || !bodyEl || !okBtn || !cancelBtn || typeof dlg.showModal !== 'function') {
      return Promise.resolve(typeof confirm === 'function' ? confirm(`${title}\n${body}`) : true);
    }
    titleEl.textContent = title || 'Confirm';
    bodyEl.textContent = body || '';
    okBtn.textContent = okLabel;
    cancelBtn.textContent = cancelLabel;
    okBtn.className = danger ? 'danger' : 'primary';
    return new Promise(resolve => {
      let settled = false;
      const finish = answer => {
        if (settled) return;
        settled = true;
        okBtn.onclick = null;
        cancelBtn.onclick = null;
        dlg.removeEventListener('close', onClose);
        dlg.removeEventListener('cancel', onCancel);
        if (dlg.open) dlg.close();
        resolve(answer);
      };
      const onClose = () => finish(false);
      const onCancel = ev => { ev?.preventDefault?.(); finish(false); };
      okBtn.onclick = () => finish(true);
      cancelBtn.onclick = () => finish(false);
      dlg.addEventListener('close', onClose);
      dlg.addEventListener('cancel', onCancel);
      if (!dlg.open) dlg.showModal();
    });
  },

  async confirmOpenRoom(role) {
    const label = roomDisplayName(role);
    const ok = await this.confirmAction({
      title: `Start ${label}?`,
      body: `${label} is not running yet. Start this room now?`,
      okLabel: 'Start',
      cancelLabel: 'Cancel',
    });
    if (!ok) return false;
    await this.openFixed(role);
    return true;
  },

  async openFixed(role) {
    if (role === 'main') return this.newRoom(null, false, 'main');
    try {
      const data = await post('api/open', { client: 'agy', role });
      await this.refresh();
      this.openRoom(data.room);
    } catch (err) {
      alert(err.message);
    }
  },

  newRoom(caseItem = null, splitIfFull = false, role = null) {
    const dialog = document.getElementById('new-dialog');
    const form = document.getElementById('new-form');
    const clientSel = form.elements.client;
    const permSel = form.elements.permission_mode;
    const permLabel = document.getElementById('new-perm-label');
    const dirSel = form.elements.dir;
    const browser = document.getElementById('dir-browser');
    document.getElementById('new-error').textContent = '';
    clientSel.textContent = '';
    for (const c of this.clients) { const o = el('option', '', CLIENT_LABELS[c] || c); o.value = c; clientSel.appendChild(o); }
    const clientKey = role ? `lastClient-${role}` : 'lastClient';
    const defaultClient = role === 'main' && this.clients.includes('agy') ? 'agy' : 'claude';
    clientSel.value = store.get(clientKey, defaultClient);
    if (!clientSel.value) clientSel.value = defaultClient;
    const syncPermOptions = () => {
      if (!permSel || !permLabel) return;
      const c = clientSel.value || '';
      const opts = c.startsWith('claude')
        ? [['', 'Default'], ['acceptEdits', 'Auto-approve edits (acceptEdits)'], ['plan', 'Plan only (plan)'], ['auto', 'Auto (auto)'], ['bypassPermissions', 'Allow all (bypassPermissions)'], ['dontAsk', 'Do not ask (dontAsk)']]
        : c.startsWith('codex')
          ? [['', 'Default'], ['workspace-write', 'Workspace write (workspace-write)'], ['read-only', 'Read-only (read-only)'], ['danger-full-access', 'Full access (danger-full-access)']]
          : c.startsWith('agy')
            ? [['', 'Default'], ['auto', 'Auto (auto)'], ['accept-edits', 'Auto-approve edits (accept-edits)'], ['plan', 'Plan only (plan)']]
            : [];
      permLabel.hidden = Boolean(role) || !opts.length;
      permSel.textContent = '';
      for (const [val, text] of opts) {
        const o = el('option', '', text);
        o.value = val;
        permSel.appendChild(o);
      }
    };
    syncPermOptions();
    clientSel.onchange = syncPermOptions;
    dirSel.closest('label').hidden = Boolean(role);
    form.elements.name.closest('label').hidden = Boolean(role);
    const recent = store.get('recentDirs', []);
    dirSel.textContent = '';
    for (const d of [this.home, ...recent.filter(d => d !== this.home)]) { const o = el('option', '', d); o.value = d; dirSel.appendChild(o); }
    const other = el('option', '', 'Choose another folder…');
    other.value = '';
    dirSel.appendChild(other);
    dirSel.value = this.home;
    browser.hidden = true;
    dirSel.onchange = () => { if (!dirSel.value) this.browseDirs(this.home); };
    form.elements.name.value = caseItem ? (caseItem.name || '').slice(0, 60) : '';
    form.onsubmit = async e => {
      if (e.submitter && e.submitter.value === 'cancel') return;
      e.preventDefault();
      const dir = dirSel.value || this.home;
      try {
        const data = caseItem
          ? await post('api/case-open', {
              client: clientSel.value,
              dir,
              id: caseItem.id || '',
              name: form.elements.name.value || caseItem.name || '',
              url: caseItem.url || '',
              status: caseItem.status || '',
              milestone: caseItem.milestone || '',
              memo: caseItem.memo || '',
              room: caseItem.room || '',
              add: Boolean(caseItem.add),
            })
          : role
            ? await post('api/open', { client: clientSel.value, role })
            : await post('api/open', {
                client: clientSel.value,
                dir,
                name: form.elements.name.value,
                ...(permSel && permSel.value ? { permission_mode: permSel.value } : {}),
              });
        store.set(clientKey, clientSel.value);
        if (!role) store.set('recentDirs', [dir, ...recent.filter(d => d !== dir)].slice(0, 5));
        dialog.close();
        await this.refresh();
        this.openRoom(data.room, (caseItem || splitIfFull) ? this.targetPane() : null, data.session_ref || null);
      } catch (err) {
        document.getElementById('new-error').textContent = err.message;
      }
    };
    dialog.showModal();
  },

  async browseDirs(path) {
    const browser = document.getElementById('dir-browser');
    const dirSel = document.getElementById('new-form').elements.dir;
    const res = await fetch(`api/dirs?path=${encodeURIComponent(path)}`);
    const data = await res.json();
    if (!res.ok) return;
    browser.hidden = false;
    document.getElementById('dir-path').textContent = data.path;
    let opt = [...dirSel.options].find(o => o.dataset.browsed);
    if (!opt) { opt = el('option'); opt.dataset.browsed = '1'; dirSel.insertBefore(opt, dirSel.lastChild); }
    opt.value = data.path;
    opt.textContent = data.path;
    dirSel.value = data.path;
    const list = document.getElementById('dir-list');
    list.textContent = '';
    if (data.parent) { const up = el('button', '', '← Up'); up.type = 'button'; up.onclick = () => this.browseDirs(data.parent); list.appendChild(up); }
    for (const name of data.dirs) {
      const b = el('button', '', `${name}/`);
      b.type = 'button';
      b.onclick = () => this.browseDirs(`${data.path}/${name}`);
      list.appendChild(b);
    }
  },

  sideFontSize() {
    const v = store.get(sideFontKey(), null);
    return v === null || !Number.isFinite(Number(v)) ? defaultSideFs() : clampSideFs(Number(v));
  },

  applySideFont() {
    const px = this.sideFontSize();
    const scale = px / defaultSideFs();
    const side = document.getElementById('side');
    if (side) {
      side.style.setProperty('--side-fs', `${px}px`);
      side.style.setProperty('--side-scale', String(scale));
    }
    if (typeof renderUsage === 'function' && this.usage) renderUsage(this.usage);
  },

  setSideFont(px) {
    store.set(sideFontKey(), clampSideFs(px));
    this.applySideFont();
  },

  bindView() {
    this.applySideFont();
    narrowQuery.addEventListener('change', () => {
      document.documentElement.classList.toggle('mobile-mode', isMobile());
      this.applySideFont();
      for (const p of this.panes) { if (p.gk) p.sendView(); else if (p.room) p.applyFont(); }
    });
    const sideBackBtn = document.getElementById('side-back-room');
    if (sideBackBtn) {
      sideBackBtn.onclick = () => {
        const target = this.returnRoom;
        this.clearReturnRoom();
        if (target) this.openRoom(target, this.menuTargetPane());
      };
    }
    const newDocOpen = document.getElementById('new-doc-open');
    const newDocPath = document.getElementById('new-doc-path');
    if (newDocOpen && newDocPath) {
      newDocOpen.onclick = () => {
        const docPath = newDocPath.value.trim();
        if (!docPath) return;
        const dlg = document.getElementById('new-dialog');
        if (dlg?.open) dlg.close();
        const pane = this.active || this.panes[0];
        if (pane?.chat?.openViewer) {
          if (pane.setChatPref) pane.setChatPref('chat');
          pane.chat.openViewer(docPath);
        }
      };
    }
    const modeAllChat = document.getElementById('mode-all-chat');
    const modeAllTerm = document.getElementById('mode-all-term');
    const modeAllToggle = document.getElementById('mode-all-toggle');
    const chatAllBtn = document.getElementById('chat-all-toggle');
    this.syncChatAllToggle = () => {
      if (typeof ChatMode === 'undefined') return;
      const roomNames = new Set((this.rooms || []).map(r => r.name));
      for (const p of this.panes) if (p.room) roomNames.add(p.room);
      const anyChat = [...roomNames].some(r => ChatMode.pref(r) === 'chat');
      if (modeAllChat) modeAllChat.setAttribute('aria-pressed', String(anyChat));
      if (modeAllTerm) modeAllTerm.setAttribute('aria-pressed', String(!anyChat));
      if (modeAllToggle) modeAllToggle.classList.toggle('is-term', !anyChat);
      if (!chatAllBtn) return;
      chatAllBtn.hidden = true;
      const label = anyChat ? 'Switch all rooms to terminal view' : 'Switch all rooms to chat view';
      chatAllBtn.title = label;
      chatAllBtn.setAttribute('aria-label', label);
    };
    const setAllMode = next => {
      if (typeof ChatMode === 'undefined') return;
      const roomNames = new Set((this.rooms || []).map(r => r.name));
      for (const p of this.panes) if (p.room) roomNames.add(p.room);
      for (const r of roomNames) ChatMode.setPref(r, next);
      for (const p of this.panes) if (p.applyView) p.applyView();
      this.syncChatAllToggle();
    };
    if (modeAllChat) modeAllChat.onclick = () => setAllMode('chat');
    if (modeAllTerm) modeAllTerm.onclick = () => setAllMode('term');
    if (modeAllToggle) {
      modeAllToggle.onclick = () => {
        if (typeof ChatMode === 'undefined') return;
        const roomNames = new Set((this.rooms || []).map(r => r.name));
        for (const p of this.panes) if (p.room) roomNames.add(p.room);
        const anyChat = [...roomNames].some(r => ChatMode.pref(r) === 'chat');
        setAllMode(anyChat ? 'term' : 'chat');
      };
    }
    if (chatAllBtn) {
      chatAllBtn.onclick = () => {
        if (typeof ChatMode === 'undefined') return;
        const roomNames = new Set((this.rooms || []).map(r => r.name));
        for (const p of this.panes) if (p.room) roomNames.add(p.room);
        const anyChat = [...roomNames].some(r => ChatMode.pref(r) === 'chat');
        setAllMode(anyChat ? 'term' : 'chat');
      };
    }
    const soundBtn = document.getElementById('sound-toggle');
    if (soundBtn) {
      const syncSound = () => {
        const on = store.get('sound', true);
        const bell = '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/>';
        const slash = on ? '' : '<line x1="3" y1="3" x2="21" y2="21"/>';
        soundBtn.innerHTML = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${bell}${slash}</svg>`;
        const label = on ? 'Attention sound ON' : 'Attention sound OFF';
        soundBtn.title = label;
        soundBtn.setAttribute('aria-label', label);
      };
      syncSound();
      soundBtn.onclick = () => {
        const next = !store.get('sound', true);
        store.set('sound', next);
        syncSound();
        if (next) { this._lastChimeAt = 0; this.playChime(); }
      };
    }
    const pick = document.getElementById('theme-select');
    for (const [name, t] of Object.entries(THEMES)) { const o = el('option', '', t.label); o.value = name; pick.appendChild(o); }
    pick.value = currentTheme();
    pick.onchange = () => {
      try { localStorage.setItem('theme', pick.value); } catch { /* storage unavailable */ }
      applyTheme(pick.value);
      for (const p of this.panes) if (p.gk) p.sendView();
    };
    addEventListener('storage', ev => {
      if (ev.key === sideFontKey()) { this.applySideFont(); return; }
      if (ev.key !== 'theme') return;
      pick.value = currentTheme();
      for (const p of this.panes) if (p.gk) p.sendView();
    });
    if (typeof document.addEventListener === 'function') {
      const clearPress = () => {
        for (const btn of document.querySelectorAll('.is-pressing')) btn.classList.remove('is-pressing');
      };
      document.addEventListener('pointerdown', ev => {
        const btn = ev.target?.closest?.('.tab button, .answers .icon-btn, .answers .topic-action, .answers .outer-foot-btn, .side-back-room, .side-tasks-link, #v-room .icon-btn, #v-room .fold-toggle, #v-room .fold-look');
        if (btn && !btn.disabled) btn.classList.add('is-pressing');
      }, { passive: true });
      document.addEventListener('pointerup', clearPress, { passive: true });
      document.addEventListener('pointercancel', clearPress, { passive: true });
    }
  },

  bindSideResizer() {
    const bar = document.getElementById('side-resizer');
    if (bar) {
      const app = document.getElementById('app');
      const width = store.get('sideWidth', 300);
      app.style.setProperty('--side-w', `${width}px`);
      bindPointerDrag(bar, () => ({
        move: ev => app.style.setProperty('--side-w', `${Math.max(180, ev.clientX)}px`),
        up: ev => store.set('sideWidth', Math.max(180, ev.clientX)),
      }));
    }
    const bindRowResizer = (barId, targetId, key, minH, maxH) => {
      const hBar = document.getElementById(barId);
      const target = document.getElementById(targetId);
      if (!hBar || !target) return;
      const saved = Number(store.get(key, 0));
      if (saved >= minH) target.style.height = `${Math.min(maxH, saved)}px`;
      bindPointerDrag(hBar, e => {
        e.preventDefault();
        const startY = e.clientY;
        const startH = target.getBoundingClientRect().height;
        const apply = ev => {
          const nextH = Math.max(minH, Math.min(maxH, Math.round(startH + (ev.clientY - startY))));
          target.style.height = `${nextH}px`;
          return nextH;
        };
        return {
          move: ev => { apply(ev); },
          up: ev => { store.set(key, apply(ev)); },
        };
      });
    };
    bindRowResizer('reports-resizer', 'report-list', 'reportsHeight', 20, 240);
    bindRowResizer('usage-resizer', 'usage', 'usageHeight', 36, 420);
  },

  bindTaskGuide() {
    const nav = document.getElementById('task-guide');
    if (!nav) return;
    const sp = new URLSearchParams(location.search);
    const fromTasks = sp.get('from') === 'tasks' || sp.get('from') === 'board';
    const roomName = sp.get('room') || '';
    const back = document.getElementById('task-back');
    const hint = document.getElementById('task-hint');
    const draftBtn = document.getElementById('task-draft');
    if (back && sp.get('from') === 'board') {
      back.href = 'board';
      back.textContent = '← TaskBoard';
    }
    if (!fromTasks && !roomName) return;
    let draft = '';
    if (roomName) {
      try { draft = sessionStorage.getItem('roomdeck-draft:' + roomName) || ''; } catch {}
    }
    if (fromTasks) nav.hidden = false;
    if (draftBtn && draft) {
      nav.hidden = false;
      draftBtn.hidden = false;
      draftBtn.textContent = 'Copy request';
      if (hint) hint.textContent = 'Request draft ready for ' + roomName;
      draftBtn.onclick = async () => {
        try {
          if (navigator.clipboard && navigator.clipboard.writeText) {
            await navigator.clipboard.writeText(draft);
          }
          try { sessionStorage.removeItem('roomdeck-draft:' + roomName); } catch {}
          draftBtn.textContent = 'Copied';
          draftBtn.disabled = true;
        } catch {
          draftBtn.textContent = 'Copy failed';
        }
      };
    } else if (hint && fromTasks) {
      hint.textContent = roomName ? `Opened ${roomName}` : '';
    }
  },
};

deck.init();
