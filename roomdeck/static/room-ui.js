'use strict';

const CHAT_ICONS = {
  chat: '<path d="M4 5h16v11H9l-5 4z"/>',
  term: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 9l3 3-3 3M13 15h4"/>',
  think: '<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z"/>',
  ok: '<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.7 2.7L16 10"/>',
  run: '<path d="M12 3a9 9 0 1 0 9 9"/>',
  ng: '<circle cx="12" cy="12" r="9"/><path d="M9 9l6 6M15 9l-6 6"/>',
  tool: '<path d="M14.7 6.3a4 4 0 0 0-5.4 5.1L4 16.7 7.3 20l5.3-5.3a4 4 0 0 0 5.1-5.4l-2.6 2.6-2.3-.6-.6-2.3z"/>',
  chev: '<path d="M9 6l6 6-6 6"/>',
  zoom: '<path d="M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7"/>',
  close: '<path d="M6 6l12 12M18 6L6 18"/>',
  prev: '<path d="M15 6l-6 6 6 6"/>',
  next: '<path d="M9 6l6 6-6 6"/>',
  dl: '<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>',
  clip: '<path d="M20 11.5l-8.2 8.2a5 5 0 0 1-7.1-7.1L13 4.3a3.3 3.3 0 0 1 4.7 4.7l-8.3 8.3a1.7 1.7 0 0 1-2.4-2.4l7.6-7.6"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  shield: '<path d="M12 3l7 3v6c0 4.5-3 7.8-7 9-4-1.2-7-4.5-7-9V6l7-3z"/>',
  send: '<path d="M12 19V5M6 11l6-6 6 6"/>',
  down: '<path d="M6 9l6 6 6-6"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  doc: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/>',
  code: '<path d="M8 9l-4 3 4 3M16 9l4 3-4 3M13 6l-2 12"/>',
  compress: '<path d="M4 14h6v6M20 10h-6V4M14 10l7-7M3 21l7-7"/>',
  progress: '<path d="M4 5h16v11H9l-5 4z"/><path d="M10.2 8.8a2 2 0 1 1 2.8 1.8c-.6.3-.8.7-.8 1.2"/><circle cx="12" cy="13.8" r=".4" fill="currentColor"/>',
  moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
  plan: '<path d="M9 7h10M9 12h10M9 17h10"/><path d="M4 7l1.2 1.2L7.5 5.8M4 12l1.2 1.2L7.5 10.8M4 17l1.2 1.2L7.5 15.8"/>',
  stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
  star: '<polygon points="12 2.5 14.9 8.5 21.5 9.4 16.7 14 17.9 20.5 12 17.4 6.1 20.5 7.3 14 2.5 9.4 9.1 8.5 12 2.5"/>',
  ai: '<path d="M12 3l2.2 6.8L21 12l-6.8 2.2L12 21l-2.2-6.8L3 12l6.8-2.2z"/>',
  chip: '<rect x="7" y="7" width="10" height="10" rx="1.5"/><path d="M9 3v4M15 3v4M9 17v4M15 17v4M3 9h4M3 15h4M17 9h4M17 15h4"/>',
  lightning: '<polygon points="13 2 4 14 11 14 10 22 20 10 13 10 13 2"/>',
  claude: '<path d="M12 3v18M4.2 7.5l15.6 9M19.8 7.5L4.2 16.5"/>',
  grok: '<circle cx="12" cy="12" r="8"/><path d="M8.5 15.5l7-7"/>',
};
const CLI_LABELS = { claude: 'Claude', codex: 'GPT', agy: 'Antigravity', grok: 'Grok' };
const CLI_BRANDS = {
  claude: { label: 'Claude', icon: 'claude', cls: 'cli-claude' },
  agy: { label: 'Antigravity', icon: 'ai', cls: 'cli-agy' },
  codex: { label: 'GPT', icon: 'term', cls: 'cli-codex' },
  grok: { label: 'Grok', icon: 'grok', cls: 'cli-grok' },
};

function cliBrandInfo(cli) {
  const key = String(cli || '').trim().toLowerCase();
  if (CLI_BRANDS[key]) return CLI_BRANDS[key];
  return { label: CLI_LABELS[key] || (cli ? String(cli) : 'AI'), icon: 'ai', cls: 'cli-other' };
}

function formatModelLabel(model, cli) {
  if (model) return String(model).replace(/^claude-/, '').replace(/-\d{8}$/, '');
  return CLI_LABELS[cli] || cli || 'AI';
}

function formatAiFooterMeta(at, model) {
  const t = chatTime(at);
  const m = model ? String(model).trim().replace(/-\d{8}$/, '') : '';
  if (t && m) return `${t} \u00b7 ${m}`;
  return t || m;
}

const CHAT_EVENT_MAX = 800;
const CHAT_URL_RE = /(?:https?:|file:\/\/)\/[^\s"'<>`\u3000-\u303f\uff00-\uffef]+/g;
const CHAT_DOC_RE = /(?<![\w.~/-])((?:~|\/)[^\s"'`<>()\[\]{}|,、。「」『』（）]*?\.(?:md|markdown|html?))(?![\w])/gi;
const MAX_PASTE_IMAGES = 6;
const MAX_IMAGE_BYTES = 10 * 1024 * 1024;

function chatDiv(cls, text) {
  const d = document.createElement('div');
  if (cls) d.className = cls;
  if (text !== undefined) d.textContent = text;
  return d;
}

function createThinkingIndicator({ extraClass = '', text = 'Thinking' } = {}) {
  const el = chatDiv(extraClass ? `chat-thinking-indicator ${extraClass}` : 'chat-thinking-indicator');
  el.setAttribute('aria-live', 'polite');
  el.dataset.status = 'thinking';
  if (text) {
    el.title = text;
    el.setAttribute('aria-label', text);
  }
  const icon = chatIcon('ai', 'ci chat-thinking-icon');
  const dots = document.createElement('span');
  dots.className = 'chat-thinking-dots';
  dots.setAttribute('aria-hidden', 'true');
  for (let i = 0; i < 3; i += 1) {
    const dot = document.createElement('span');
    dot.className = 'chat-thinking-dot';
    dots.append(dot);
  }
  el.append(icon, dots);
  return el;
}

function chatIcon(name, cls = 'ci') {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('class', cls);
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('aria-hidden', 'true');
  svg.innerHTML = CHAT_ICONS[name] || '';
  return svg;
}

function chatButton(icon, title, cls = 'cb') {
  const b = document.createElement('button');
  b.type = 'button';
  b.className = cls;
  b.title = title;
  b.setAttribute('aria-label', title);
  b.append(chatIcon(icon));
  return b;
}

function chatTime(ts) {
  if (!ts) return '';
  const d = new Date(ts);
  if (Number.isNaN(d.getTime())) return '';
  return d.toLocaleTimeString('ja-JP', { hour: '2-digit', minute: '2-digit' });
}

function trimChatUrl(raw) {
  let s = raw;
  while (s.length > 8 && /[。、．，）」』】〉》〕］｝・：；！？,;:!?]$/.test(s)) s = s.slice(0, -1);
  return s;
}

function chatText(node, text) {
  const tokens = [];
  for (const m of text.matchAll(CHAT_URL_RE)) {
    const url = trimChatUrl(m[0]);
    tokens.push({ start: m.index, end: m.index + url.length, kind: 'url', value: url });
  }
  for (const m of text.matchAll(CHAT_DOC_RE)) {
    const p = m[1];
    if (!tokens.some(t => m.index < t.end && m.index + p.length > t.start)) {
      tokens.push({ start: m.index, end: m.index + p.length, kind: 'doc', value: p });
    }
  }
  tokens.sort((a, b) => a.start - b.start);
  let last = 0;
  for (const tok of tokens) {
    if (tok.start < last) continue;
    if (tok.start > last) node.append(text.slice(last, tok.start));
    if (tok.kind === 'url') {
      if (tok.value.startsWith('file://')) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'file-url-link';
        btn.dataset.fileUrl = tok.value;
        btn.title = `Open ${tok.value}`;
        btn.textContent = tok.value;
        node.append(btn);
      } else {
        const a = document.createElement('a');
        a.href = tok.value;
        a.target = '_blank';
        a.rel = 'noopener';
        a.textContent = tok.value;
        node.append(a);
      }
    } else {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'doc-link';
      btn.dataset.docPath = tok.value;
      btn.title = `Open ${tok.value}`;
      btn.textContent = tok.value;
      node.append(btn);
    }
    last = tok.end;
  }
  if (last < text.length) node.append(text.slice(last));
}

function appendInlineMarkdown(node, text) {
  const tokenRe = /`([^`\n]+)`|\*\*([^*\n]+)\*\*|~~([^~\n]+)~~|\*([^*\n]+)\*|\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g;
  let last = 0;
  for (const m of text.matchAll(tokenRe)) {
    if (m.index > last) chatText(node, text.slice(last, m.index));
    if (m[1] !== undefined) {
      const code = document.createElement('code');
      code.textContent = m[1];
      node.append(code);
    } else if (m[2] !== undefined) {
      const strong = document.createElement('strong');
      chatText(strong, m[2]);
      node.append(strong);
    } else if (m[3] !== undefined) {
      const del = document.createElement('del');
      chatText(del, m[3]);
      node.append(del);
    } else if (m[4] !== undefined) {
      const em = document.createElement('em');
      chatText(em, m[4]);
      node.append(em);
    } else if (m[5] !== undefined && m[6] !== undefined) {
      const a = document.createElement('a');
      a.href = m[6];
      a.target = '_blank';
      a.rel = 'noopener';
      a.textContent = m[5];
      node.append(a);
    }
    last = m.index + m[0].length;
  }
  if (last < text.length) chatText(node, text.slice(last));
}

function diffCountsFromLines(lines) {
  let add = 0, del = 0;
  for (const line of lines) {
    if (line.startsWith('+++') || line.startsWith('---')) continue;
    if (line.startsWith('+')) add += 1;
    else if (line.startsWith('-')) del += 1;
  }
  return { add, del };
}

function makeDiffBadge(add, del) {
  const span = document.createElement('span');
  span.className = 'diff-stat';
  if (add > 0) {
    const a = document.createElement('span');
    a.className = 'add';
    a.textContent = `+${add}`;
    span.append(a);
  }
  if (del > 0) {
    if (add > 0) span.append(' ');
    const d = document.createElement('span');
    d.className = 'del';
    d.textContent = `-${del}`;
    span.append(d);
  }
  return span;
}

function makeDraftBox(codeText) {
  const wrap = chatDiv('chat-draft');
  const head = chatDiv('chat-draft-head');
  const label = document.createElement('span');
  label.className = 'lang';
  label.textContent = 'Draft';
  const copyBtn = chatButton('copy', 'Copy draft', 'cb chat-code-copy');
  copyBtn.dataset.code = codeText;
  head.append(label, copyBtn);
  const body = chatDiv('chat-draft-body');
  body.textContent = codeText;
  wrap.append(head, body);
  return wrap;
}

function makeCodeBlock(lang, codeText) {
  if (lang === 'text') return makeDraftBox(codeText);
  const wrap = chatDiv('chat-code');
  const head = chatDiv('chat-code-head');
  const label = document.createElement('span');
  label.className = 'lang';
  label.textContent = lang || 'code';
  head.append(label);

  const lines = codeText.split('\n');
  const isDiff = lang === 'diff' || lang === 'patch' ||
    (lines.some(l => l.startsWith('@@ ')) && lines.some(l => l.startsWith('+') || l.startsWith('-')));
  if (isDiff) {
    const { add, del } = diffCountsFromLines(lines);
    if (add || del) head.append(makeDiffBadge(add, del));
  }

  const copyBtn = chatButton('copy', 'Copy code', 'cb chat-code-copy');
  copyBtn.dataset.code = codeText;
  head.append(copyBtn);

  const pre = document.createElement('pre');
  const code = document.createElement('code');
  if (isDiff) {
    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      const row = document.createElement('span');
      row.className = 'diff-line';
      if (line.startsWith('@@')) row.classList.add('diff-hunk');
      else if (line.startsWith('+') && !line.startsWith('+++')) row.classList.add('diff-add');
      else if (line.startsWith('-') && !line.startsWith('---')) row.classList.add('diff-del');
      row.textContent = i < lines.length - 1 ? `${line}\n` : line;
      code.append(row);
    }
  } else {
    code.textContent = codeText;
  }
  pre.append(code);
  wrap.append(head, pre);
  return wrap;
}

function splitTableRow(line) {
  const trimmed = line.trim().replace(/^\|/, '').replace(/\|$/, '');
  return trimmed.split('|').map(c => c.trim());
}

function isTableSep(line) {
  return /^\s*\|?(\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?\s*$/.test(line);
}

function renderMarkdown(node, text) {
  const lines = String(text || '').replace(/\r\n/g, '\n').split('\n');
  let i = 0;
  let para = [];
  const flushPara = () => {
    if (!para.length) return;
    const p = document.createElement('p');
    for (const line of para) {
      const span = document.createElement('span');
      span.className = /^\s*・/.test(line) ? 'chat-line is-bullet' : 'chat-line';
      appendInlineMarkdown(span, line);
      p.append(span);
    }
    node.append(p);
    para = [];
  };

  while (i < lines.length) {
    const line = lines[i];
    const fence = line.match(/^```([a-zA-Z0-9_+-]*)\s*$/);
    if (fence) {
      flushPara();
      const lang = fence[1].toLowerCase();
      const buf = [];
      i += 1;
      while (i < lines.length && !/^```\s*$/.test(lines[i])) {
        buf.push(lines[i]);
        i += 1;
      }
      if (i < lines.length) i += 1;
      node.append(makeCodeBlock(lang, buf.join('\n')));
      continue;
    }

    if (!line.trim()) {
      flushPara();
      i += 1;
      continue;
    }

    if (/^---+$|^\*\*\*+$/.test(line.trim())) {
      flushPara();
      node.append(document.createElement('hr'));
      i += 1;
      continue;
    }

    const heading = line.match(/^(#{1,6})\s+(.+)$/);
    if (heading) {
      flushPara();
      const h = document.createElement(`h${heading[1].length}`);
      appendInlineMarkdown(h, heading[2]);
      node.append(h);
      i += 1;
      continue;
    }

    if (line.includes('|') && i + 1 < lines.length && isTableSep(lines[i + 1])) {
      flushPara();
      const table = document.createElement('table');
      const thead = document.createElement('thead');
      const trHead = document.createElement('tr');
      for (const cell of splitTableRow(line)) {
        const th = document.createElement('th');
        appendInlineMarkdown(th, cell);
        trHead.append(th);
      }
      thead.append(trHead);
      table.append(thead);
      const tbody = document.createElement('tbody');
      i += 2;
      while (i < lines.length && lines[i].includes('|') && lines[i].trim()) {
        const tr = document.createElement('tr');
        for (const cell of splitTableRow(lines[i])) {
          const td = document.createElement('td');
          appendInlineMarkdown(td, cell);
          tr.append(td);
        }
        tbody.append(tr);
        i += 1;
      }
      table.append(tbody);
      node.append(table);
      continue;
    }

    if (/^>\s?/.test(line)) {
      flushPara();
      const bq = document.createElement('blockquote');
      const buf = [];
      while (i < lines.length && /^>\s?/.test(lines[i])) {
        buf.push(lines[i].replace(/^>\s?/, ''));
        i += 1;
      }
      appendInlineMarkdown(bq, buf.join('\n'));
      node.append(bq);
      continue;
    }

    if (/^\s*[-*+]\s+/.test(line) || /^\s*\d+\.\s+/.test(line)) {
      flushPara();
      const ordered = /^\s*\d+\.\s+/.test(line);
      const list = document.createElement(ordered ? 'ol' : 'ul');
      const itemRe = ordered ? /^\s*\d+\.\s+(.*)$/ : /^\s*[-*+]\s+(.*)$/;
      while (i < lines.length) {
        const m = lines[i].match(itemRe);
        if (!m) break;
        const li = document.createElement('li');
        const task = !ordered && m[1].match(/^\[( |x|X)\]\s+(.*)$/);
        if (task) {
          li.className = 'task-item';
          const cb = document.createElement('input');
          cb.type = 'checkbox';
          cb.disabled = true;
          cb.checked = task[1].toLowerCase() === 'x';
          li.append(cb, ' ');
          appendInlineMarkdown(li, task[2]);
        } else {
          appendInlineMarkdown(li, m[1]);
        }
        list.append(li);
        i += 1;
      }
      node.append(list);
      continue;
    }

    para.push(line);
    i += 1;
  }
  flushPara();
}

function isRecommendedOption(opt) {
  const label = String(opt?.label || '');
  const desc = String(opt?.description || '');
  return /\(Recommended\)|（推奨）|推奨|おすすめ/i.test(`${label} ${desc}`);
}

function guardTwoStepButton(button, onConfirm, { armedLabel = 'Press again to send', timeoutMs = 4000 } = {}) {
  if (!button || typeof onConfirm !== 'function') return null;
  const baseTitle = button.getAttribute('title') || button.title || '';
  const baseAria = button.getAttribute('aria-label') || baseTitle;
  let timer = null;
  let outsideHandler = null;
  const doc = button.ownerDocument || (typeof document !== 'undefined' ? document : null);

  const disarm = () => {
    if (timer) { clearTimeout(timer); timer = null; }
    if (outsideHandler && doc?.removeEventListener) {
      doc.removeEventListener('pointerdown', outsideHandler, true);
      outsideHandler = null;
    }
    if (button.dataset) delete button.dataset.armed;
    button.classList?.remove('is-armed');
    button.setAttribute?.('aria-pressed', 'false');
    if (baseTitle) { button.title = baseTitle; button.setAttribute?.('title', baseTitle); }
    if (baseAria) button.setAttribute?.('aria-label', baseAria);
  };

  const arm = () => {
    disarm();
    if (button.dataset) button.dataset.armed = 'true';
    button.classList?.add('is-armed');
    button.setAttribute?.('aria-pressed', 'true');
    button.title = armedLabel;
    button.setAttribute?.('title', armedLabel);
    button.setAttribute?.('aria-label', armedLabel);
    timer = setTimeout(disarm, timeoutMs);
    if (doc?.addEventListener) {
      outsideHandler = e => {
        if (!button.contains?.(e?.target)) disarm();
      };
      doc.addEventListener('pointerdown', outsideHandler, true);
    }
  };

  button.setAttribute?.('aria-pressed', 'false');
  button.onclick = e => {
    if (button.dataset?.armed === 'true') {
      disarm();
      onConfirm(e);
      return;
    }
    arm();
  };
  return { disarm, isArmed: () => button.dataset?.armed === 'true' };
}

function createRoomBottomBar({
  el = null,
  extraControls = [],
  onChoice = null,
  onCompact = null,
  onProgress = null,
  onWrapup = null,
  onToggleView = null,
} = {}) {
  const node = el || document.createElement('footer');
  if (!el) {
    node.className = 'pane-footer answers';
    node.setAttribute('role', 'toolbar');
  }
  let choices = node.querySelector('.choices');
  let choiceNumGroup = node.querySelector('.choice-num-group');
  if (!choices) {
    choices = document.createElement('span');
    choices.className = 'choices';
    choiceNumGroup = document.createElement('span');
    choiceNumGroup.className = 'choice-num-group';
    for (const word of ['yes', 'no', '', '1', '2', '3', '4', '5']) {
      if (!word) { choices.append(choiceNumGroup); continue; }
      const b = document.createElement('button');
      b.type = 'button';
      b.className = word === 'yes' || word === 'no' ? 'choice-yn' : 'choice-num';
      b.textContent = word === 'yes' ? 'YES' : word === 'no' ? 'No' : word;
      b.dataset.word = word;
      b.title = word === 'yes' ? 'Yes (Y)' : word === 'no' ? 'No (N)' : word;
      if (word === 'yes' || word === 'no') choices.append(b);
      else choiceNumGroup.append(b);
    }
  }
  let footerGroup = node.querySelector('.footer-icon-group');
  let compactBtn = node.querySelector('#footer-compact-btn');
  let progressBtn = node.querySelector('#footer-progress-btn');
  let wrapupBtn = node.querySelector('#footer-wrapup-btn');
  let viewBtn = node.querySelector('#footer-view-btn');
  if (!footerGroup) {
    footerGroup = document.createElement('span');
    footerGroup.className = 'footer-icon-group';
    compactBtn = chatButton('compress', 'Compact conversation', 'cb outer-foot-btn');
    progressBtn = chatButton('progress', 'Check progress', 'cb outer-foot-btn');
    wrapupBtn = chatButton('moon', 'Wrap up session', 'cb outer-foot-btn wrapup');
    viewBtn = chatButton('term', 'Switch to terminal view', 'cb outer-foot-btn');
    footerGroup.append(compactBtn, progressBtn, wrapupBtn, viewBtn);
  }
  if (!el) {
    const grow = document.createElement('span');
    grow.className = 'grow';
    node.append(choices, grow, ...extraControls, footerGroup);
  }
  if (onChoice) {
    choices.onpointerdown = e => e.preventDefault();
    choices.onclick = e => {
      const word = e.target.closest('button')?.dataset.word;
      if (word) onChoice(word);
    };
  }
  if (onCompact && compactBtn) compactBtn.onclick = onCompact;
  if (onProgress && progressBtn) progressBtn.onclick = onProgress;
  if (onWrapup && wrapupBtn) {
    guardTwoStepButton(wrapupBtn, onWrapup, { armedLabel: 'Press again to wrap up session' });
  }
  if (onToggleView && viewBtn) viewBtn.onclick = onToggleView;

  const setViewMode = mode => {
    const isChat = mode === 'chat';
    choices.hidden = isChat;
    if (viewBtn) {
      viewBtn.classList.toggle('answers-chat-btn', !isChat);
      viewBtn.classList.toggle('is-active', !isChat);
      const label = isChat ? 'Switch to terminal view' : 'Switch to chat view';
      viewBtn.title = label;
      viewBtn.setAttribute('aria-label', label);
      const ico = chatIcon(isChat ? 'term' : 'chat');
      if (typeof viewBtn.replaceChildren === 'function') viewBtn.replaceChildren(ico);
      else { viewBtn.innerHTML = ''; viewBtn.append(ico); }
    }
  };
  return { node, choices, choiceNumGroup, footerGroup, compactBtn, progressBtn, wrapupBtn, viewBtn, setViewMode };
}

const SHARED_MODEL_OPTIONS = {
  claude: [
    { id: 'claude-opus-4-6', label: 'Opus 4.6' },
    { id: 'claude-sonnet-4-6', label: 'Sonnet 4.6' },
    { id: 'claude-haiku-4-5', label: 'Haiku 4.5' },
  ],
  codex: [
    { id: 'gpt-5.4', label: 'GPT-5.4' },
    { id: 'o3', label: 'o3' },
  ],
  agy: [
    { id: 'gemini-4-hydrogen-medium', label: 'Gemini 4 Hydrogen (Medium)' },
    { id: 'gemini-4-neon-high', label: 'Gemini 4 Neon (High)' },
    { id: 'gemini-4-carbon-high', label: 'Gemini 4 Carbon (High)' },
  ],
  grok: [
    { id: 'grok-4.7', label: 'Grok 4.7' },
  ],
};

const SHARED_EFFORT_OPTIONS = {
  claude: ['low', 'medium', 'high', 'max'],
  codex: ['low', 'medium', 'high', 'xhigh'],
  agy: ['low', 'medium', 'high'],
  grok: ['low', 'medium', 'high'],
};

const SHARED_SLASH_COMMANDS = {
  claude: [
    ['/model', 'Switch model (saves default; press s for temporary)'],
    ['/effort', 'Switch reasoning effort (saves default)'],
    ['/compact', 'Compact conversation to save context'],
    ['/clear', 'Clear conversation history'],
    ['/context', 'Check context usage'],
    ['/cost', 'Check token usage and cost'],
    ['/plan', 'Switch to plan mode'],
    ['/permissions', 'View or change permissions'],
    ['/status', 'Check session status'],
    ['/help', 'Show help'],
  ],
  codex: [
    ['/model', 'Switch model and reasoning effort'],
    ['/approvals', 'Change approval policy'],
    ['/permissions', 'Check sandbox and permissions'],
    ['/compact', 'Compact conversation'],
    ['/new', 'Start a new thread'],
    ['/diff', 'Show current diff'],
    ['/status', 'Check session status'],
  ],
  agy: [
    ['/model', 'Switch model'],
    ['/effort', 'Switch reasoning effort'],
    ['/compact', 'Compact conversation'],
    ['/clear', 'Clear conversation history'],
    ['/status', 'Check session status'],
  ],
  grok: [
    ['/model', 'Switch model'],
    ['/compact', 'Compact conversation'],
    ['/clear', 'Clear conversation history'],
    ['/status', 'Check session status'],
  ],
};

function buildAskHistoryNode(ev) {
  const isError = ev && ev.status === 'error';
  const wrap = chatDiv(`ask-history-blk ${isError ? 'st-ng' : 'st-ok'}`);
  const questions = Array.isArray(ev?.questions) && ev.questions.length
    ? ev.questions
    : [{
      question: ev?.question || '',
      options: Array.isArray(ev?.options) ? ev.options : [],
      answer: ev?.answer || '',
      selected: Array.isArray(ev?.selected) ? ev.selected : [],
    }];

  questions.forEach((q, qIdx) => {
    const item = chatDiv('ask-history-item');
    const head = chatDiv('ask-history-head');
    if (qIdx === 0) {
      const st = document.createElement('span');
      st.className = 'ask-history-st';
      st.append(chatIcon(isError ? 'ng' : 'ok', 'ci'));
      head.append(st);
    }
    const qEl = chatDiv('ask-history-q', q.question || 'Question');
    head.append(qEl);
    item.append(head);

    const opts = Array.isArray(q.options) ? q.options : [];
    const selectedSet = new Set(Array.isArray(q.selected) ? q.selected : []);
    const ansText = String(q.answer || '').trim();
    let matchedAny = false;

    if (opts.length) {
      const list = chatDiv('ask-history-opts');
      opts.forEach((opt, idx) => {
        const label = typeof opt === 'string' ? opt : (opt?.label || '');
        const isChosen = selectedSet.has(label) || (ansText && (ansText === label || ansText === String(idx + 1) || ansText === `${idx + 1}. ${label}`));
        if (isChosen) matchedAny = true;
        const row = chatDiv('ask-history-opt' + (isChosen ? ' is-chosen' : ''));
        const num = document.createElement('span');
        num.className = 'ask-history-num';
        num.textContent = String(idx + 1);
        const lbl = document.createElement('span');
        lbl.className = 'ask-history-lbl';
        lbl.textContent = label;
        row.append(num, lbl);
        if (isChosen) {
          const chk = document.createElement('span');
          chk.className = 'ask-history-check';
          chk.append(chatIcon('check', 'ci'));
          row.append(chk);
        }
        list.append(row);
      });
      item.append(list);
    }

    if (ansText && !matchedAny) {
      const ansRow = chatDiv('ask-history-answer');
      const badge = document.createElement('span');
      badge.className = 'ask-history-ans-badge';
      badge.textContent = isError ? 'Interrupted' : 'Answered';
      const txt = document.createElement('span');
      txt.className = 'ask-history-ans-text';
      txt.textContent = ansText;
      ansRow.append(badge, txt);
      item.append(ansRow);
    } else if (!ansText && isError) {
      const ansRow = chatDiv('ask-history-answer');
      const badge = document.createElement('span');
      badge.className = 'ask-history-ans-badge is-error';
      badge.textContent = 'Cancelled';
      ansRow.append(badge);
      item.append(ansRow);
    }
    wrap.append(item);
  });
  return wrap;
}

function initAutoHideScrollbars(doc = typeof document !== 'undefined' ? document : null, delayMs = 900) {
  if (!doc || typeof doc.addEventListener !== 'function') return;
  const scrollTimers = new WeakMap();
  doc.addEventListener('scroll', event => {
    const raw = event && event.target;
    const target = raw === doc ? (doc.scrollingElement || doc.documentElement) : raw;
    if (!target || !target.classList || typeof target.classList.add !== 'function') return;
    target.classList.add('is-scrolling');
    const prev = scrollTimers.get(target);
    if (prev) clearTimeout(prev);
    const timer = setTimeout(() => {
      scrollTimers.delete(target);
      target.classList.remove('is-scrolling');
    }, delayMs);
    scrollTimers.set(target, timer);
  }, { capture: true, passive: true });
}

if (typeof document !== 'undefined') initAutoHideScrollbars(document);
