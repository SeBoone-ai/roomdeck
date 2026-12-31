'use strict';

const MAX_DROP_FILES = 10;
const MAX_DROP_BYTES = 50 * 1024 * 1024;
const LARGE_PASTE_BYTES = 32 * 1024;
const PROMPT_HISTORY_LIMIT = 50;

// Check Anthropic before OpenAI because both use sk- prefixes.
const SECRET_KEY_PATTERNS = [
  ['Anthropic API key', /\bsk-ant-[A-Za-z0-9_-]{20,}\b/g],
  ['OpenAI API key', /\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}\b/g],
  ['GitHub token', /\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b/g],
  ['GitHub token', /\bgithub_pat_[A-Za-z0-9_]{30,}\b/g],
  ['AWS access key', /\b(?:AKIA|ASIA)[0-9A-Z]{16}\b/g],
  ['Slack token', /\bxox[baprs]-[A-Za-z0-9-]{10,}\b/g],
  ['Google API key', /\bAIza[0-9A-Za-z_-]{35}\b/g],
  ['Private key block', /-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----(?:[\s\S]*?-----END (?:[A-Z0-9 ]+ )?PRIVATE KEY-----)?/g],
];

function detectSecrets(text) {
  if (typeof text !== 'string' || !text) return [];
  const found = [];
  for (const [label, re] of SECRET_KEY_PATTERNS) {
    re.lastIndex = 0;
    if (re.test(text) && !found.includes(label)) found.push(label);
  }
  return found;
}

function redactSecrets(text) {
  if (typeof text !== 'string' || !text) return text;
  let out = text;
  for (const [label, re] of SECRET_KEY_PATTERNS) {
    re.lastIndex = 0;
    const replacement = label === 'Private key block' ? '[REDACTED PRIVATE KEY]' : '[REDACTED]';
    out = out.replace(re, replacement);
  }
  return out;
}

function utf8ByteLength(text) {
  if (typeof text !== 'string' || !text) return 0;
  if (typeof TextEncoder !== 'undefined') return new TextEncoder().encode(text).length;
  let bytes = 0;
  for (let i = 0; i < text.length; i++) {
    const c = text.charCodeAt(i);
    if (c < 0x80) bytes += 1;
    else if (c < 0x800) bytes += 2;
    else if (c >= 0xd800 && c <= 0xdbff) { bytes += 4; i++; }
    else bytes += 3;
  }
  return bytes;
}

const PromptHistory = {
  key: room => `roomdeck:prompt-history:${room}`,
  load(room) {
    if (!room) return [];
    try {
      const parsed = JSON.parse(localStorage.getItem(PromptHistory.key(room)) || '[]');
      return Array.isArray(parsed) ? parsed.filter(x => typeof x === 'string' && x.trim()) : [];
    } catch { return []; }
  },
  push(room, text) {
    if (!room || typeof text !== 'string') return;
    const clean = text.trim();
    if (!clean) return;
    // Defense in depth: never persist secret-matching prompts in localStorage.
    if (detectSecrets(clean).length > 0) return;
    const list = PromptHistory.load(room);
    if (list[list.length - 1] === clean) return;
    list.push(clean);
    const trimmed = list.length > PROMPT_HISTORY_LIMIT ? list.slice(list.length - PROMPT_HISTORY_LIMIT) : list;
    try { localStorage.setItem(PromptHistory.key(room), JSON.stringify(trimmed)); } catch { /* storage unavailable */ }
  },
};

// Chat view of a room, built from the CLI's own transcript (api/chat/stream). The terminal view stays one click away.
const ChatMode = {
  key: room => `chatview:${room}`,
  pref(room) {
    try { return localStorage.getItem(ChatMode.key(room)) === 'term' ? 'term' : 'chat'; } catch { return 'chat'; }
  },
  setPref(room, value) {
    try { localStorage.setItem(ChatMode.key(room), value === 'term' ? 'term' : 'chat'); } catch { /* storage unavailable */ }
  },
  view({ available, pref, unbound }) { return available && pref === 'chat' && !unbound ? 'chat' : 'term'; },
};

const SLASH_COMMANDS = typeof SHARED_SLASH_COMMANDS !== 'undefined' ? SHARED_SLASH_COMMANDS : {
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
    ['/review', 'Review changes'],
  ],
  agy: [
    ['/model', 'One-shot model override (/model <model> <prompt>)'],
    ['/effort', 'Switch reasoning effort (saves default)'],
    ['/compact', 'Compact conversation'],
    ['/clear', 'Clear conversation'],
    ['/status', 'Check status'],
    ['/help', 'Show help'],
  ],
};

function toolDiffStats(ev) {
  const args = ev.args || {};
  let add = 0;
  let del = 0;
  const countLines = s => (typeof s === 'string' && s.length ? s.split('\n').length : 0);
  if (typeof args.Target === 'string' || typeof args.Replacement === 'string') {
    del += countLines(args.Target);
    add += countLines(args.Replacement);
  } else if (typeof args.TargetContent === 'string' || typeof args.ReplacementContent === 'string') {
    del += countLines(args.TargetContent);
    add += countLines(args.ReplacementContent);
  } else if (typeof args.old_string === 'string' || typeof args.new_string === 'string') {
    del += countLines(args.old_string);
    add += countLines(args.new_string);
  } else if (typeof args.patch === 'string' || typeof args.diff === 'string') {
    const counts = diffCountsFromLines((args.patch || args.diff).split('\n'));
    add += counts.add;
    del += counts.del;
  } else if (typeof args.CodeContent === 'string' || typeof args.content === 'string') {
    if (ev.name === 'write_to_file' || ev.name === 'Write') add += countLines(args.CodeContent || args.content);
  }
  return (add || del) ? { add, del } : null;
}

class ChatLightbox {
  constructor() {
    this.node = chatDiv('chat-lb');
    this.node.hidden = true;
    this.node.setAttribute('role', 'dialog');
    this.node.setAttribute('aria-modal', 'true');
    this.node.setAttribute('aria-label', 'Image preview');
    const bar = chatDiv('chat-lb-bar');
    this.cap = chatDiv('chat-lb-cap');
    this.dl = document.createElement('a');
    this.dl.className = 'cb';
    this.dl.title = 'Save image';
    this.dl.setAttribute('aria-label', 'Save image');
    this.dl.append(chatIcon('dl'));
    this.closeBtn = chatButton('close', 'Close (Esc)');
    bar.append(this.cap, this.dl, this.closeBtn);
    const stage = chatDiv('chat-lb-stage');
    this.prevBtn = chatButton('prev', 'Previous image', 'cb nav');
    this.nextBtn = chatButton('next', 'Next image', 'cb nav');
    this.img = document.createElement('img');
    this.img.alt = '';
    stage.append(this.prevBtn, this.img, this.nextBtn);
    this.node.append(bar, stage);
    this.closeBtn.onclick = () => this.close();
    this.prevBtn.onclick = () => this.step(-1);
    this.nextBtn.onclick = () => this.step(1);
    this.node.addEventListener('click', e => { if (e.target === this.node || e.target === stage) this.close(); });
    document.addEventListener('keydown', e => {
      if (this.node.hidden) return;
      if (e.key === 'Escape') { e.preventDefault(); this.close(); }
      if (e.key === 'ArrowLeft') this.step(-1);
      if (e.key === 'ArrowRight') this.step(1);
    }, true);
    document.body.append(this.node);
  }

  open(list, index) {
    this.list = list;
    this.index = index;
    this.show();
    this.node.hidden = false;
    this.closeBtn.focus();
  }

  step(d) { if (this.list?.length) { this.index = (this.index + d + this.list.length) % this.list.length; this.show(); } }

  show() {
    const im = this.list[this.index];
    this.img.src = im.src;
    this.img.alt = im.name;
    this.dl.href = im.src;
    this.dl.setAttribute('download', im.name);
    this.cap.textContent = `${this.index + 1}/${this.list.length}  ${im.name}`;
    this.prevBtn.hidden = this.nextBtn.hidden = this.list.length < 2;
  }

  close() { this.node.hidden = true; this.img.removeAttribute('src'); }
}

class ChatView {
  constructor(pane) {
    this.pane = pane;
    this.room = null;
    this.cli = null;
    this.model = '';
    this.effort = '';
    this.permissionMode = '';
    this.pickerSeq = 0;
    this.contextUsage = null;
    this.openTurn = false;
    this.roomState = '';
    this.needsTerminal = false;
    this._awaitingTurnStart = false;
    this.pendingAction = null;
    this.answeredActionIds = new Set();
    this._respondingActionId = null;
    this._lastActionRespondedAt = 0;
    this._actionCooldownTimer = null;
    this._thinkingNode = null;
    this._provisionalAskNode = null;
    this.source = null;
    this.unbound = false;
    this.pendingFollowups = [];
    this._followupSeq = 0;
    this._flushingFollowups = false;
    this.slashIndex = 0;
    this.slashItems = [];
    this._historyIdx = -1;
    this._historyDraft = '';
    this._secretTainted = false;
    this._pendingSecret = null;
    this._rawPasteBypassUntil = 0;
    this.viewerData = null;
    this.viewerMode = 'rendered';
    this._userScrolledUp = false;
    this._lastScrollTop = 0;
    this._suppressScrollDetect = false;
    this.node = chatDiv('chat-view');
    this.node.hidden = true;
    this.mainCol = chatDiv('chat-main');
    this.banner = chatDiv('chat-banner');
    this.banner.hidden = true;
    this.bannerText = document.createElement('span');
    this.bannerText.textContent = 'Action required in terminal view';
    this.bannerBtn = chatButton('term', 'Switch to terminal view');
    this.banner.append(this.bannerText, this.bannerBtn);
    this.log = chatDiv('chat-log');
    this.log.setAttribute('role', 'log');
    this.log.setAttribute('aria-live', 'polite');
    this.actionDock = chatDiv('chat-action-dock');
    this.actionDock.hidden = true;
    this.slashMenu = chatDiv('slash-menu');
    this.slashMenu.hidden = true;
    this.composerNote = chatDiv('composer-note');
    this.composerNote.hidden = true;
    this.secretWarn = chatDiv('secret-warn');
    this.secretWarn.hidden = true;
    this.secretWarn.setAttribute('role', 'alert');
    this.secretWarnText = chatDiv('secret-warn-text');
    this.secretWarnActions = chatDiv('secret-warn-actions');
    this.secretRedactBtn = document.createElement('button');
    this.secretRedactBtn.type = 'button';
    this.secretRedactBtn.className = 'secret-warn-btn';
    this.secretRedactBtn.textContent = 'Redact & Insert';
    this.secretCancelBtn = document.createElement('button');
    this.secretCancelBtn.type = 'button';
    this.secretCancelBtn.className = 'secret-warn-btn';
    this.secretCancelBtn.textContent = 'Cancel';
    this.secretProceedBtn = document.createElement('button');
    this.secretProceedBtn.type = 'button';
    this.secretProceedBtn.className = 'secret-warn-btn is-proceed';
    this.secretProceedBtn.textContent = 'Proceed';
    this.secretWarnActions.append(this.secretRedactBtn, this.secretCancelBtn, this.secretProceedBtn);
    this.secretWarn.append(this.secretWarnText, this.secretWarnActions);
    this.form = document.createElement('form');
    this.form.className = 'chat-composer';
    this.attach = chatButton('plus', 'Attach file');
    this.refBtn = document.createElement('button');
    this.refBtn.type = 'button';
    this.refBtn.className = 'cb composer-sym';
    this.refBtn.textContent = '@';
    this.refBtn.title = 'Insert file reference';
    this.refBtn.setAttribute('aria-label', 'Insert file reference');
    this.cmdBtn = document.createElement('button');
    this.cmdBtn.type = 'button';
    this.cmdBtn.className = 'cb composer-sym';
    this.cmdBtn.textContent = '/';
    this.cmdBtn.title = 'Search or insert slash command';
    this.cmdBtn.setAttribute('aria-label', 'Search or insert slash command');
    this.modelPill = document.createElement('button');
    this.modelPill.type = 'button';
    this.modelPill.className = 'composer-pill model-pill';
    this.modelPill.hidden = true;
    this.effortPill = document.createElement('button');
    this.effortPill.type = 'button';
    this.effortPill.className = 'composer-pill effort-pill';
    this.effortPill.hidden = true;
    this.ctxRing = document.createElement('span');
    this.ctxRing.className = 'ctx-ring';
    this.ctxRing.title = 'Context usage';
    this.ctxRing.hidden = true;
    this.modePill = document.createElement('span');
    this.modePill.className = 'composer-pill mode-pill';
    this.modePill.hidden = true;
    this.planMode = false;
    this.planBtn = chatButton('plan', 'Toggle plan mode (prefixes /plan on next send)', 'cb plan-btn');
    this.planBtn.setAttribute('aria-pressed', 'false');
    this.stopBtn = chatButton('stop', 'Stop running task (Esc when empty)', 'cb stop-btn');
    this.stopBtn.hidden = true;
    this.composerPopup = chatDiv('composer-popup');
    this.composerPopup.hidden = true;
    this.file = document.createElement('input');
    this.file.type = 'file';
    this.file.multiple = true;
    this.file.hidden = true;
    this.input = document.createElement('textarea');
    this.input.rows = 1;
    this.input.placeholder = 'Type a message...';
    this.input.setAttribute('aria-label', 'Message input');
    this.sendBtn = chatButton('send', 'Send', 'cb send');
    this.sendBtn.type = 'submit';
    const bar = chatDiv('chat-composer-bar');
    const barLeft = chatDiv('chat-composer-left');
    const barRight = chatDiv('chat-composer-right');
    barLeft.append(this.attach, this.refBtn, this.cmdBtn, this.modelPill, this.effortPill);
    barRight.append(this.ctxRing, this.modePill, this.planBtn, this.stopBtn, this.sendBtn);
    bar.append(barLeft, barRight);
    this.form.append(this.slashMenu, this.composerPopup, this.secretWarn, this.composerNote, this.file, this.input, bar);
    this.mainCol.append(this.banner, this.log, this.actionDock, this.form);
    this.viewer = chatDiv('chat-viewer');
    this.viewer.hidden = true;
    const vHead = chatDiv('chat-viewer-head');
    this.viewerTitle = chatDiv('chat-viewer-title');
    this.viewerToggle = chatButton('code', 'Switch to source view', 'cb viewer-toggle');
    this.viewerClose = chatButton('close', 'Close viewer', 'cb viewer-close');
    vHead.append(this.viewerTitle, this.viewerToggle, this.viewerClose);
    this.viewerBody = chatDiv('chat-viewer-body');
    this.viewer.append(vHead, this.viewerBody);
    this.node.append(this.mainCol, this.viewer);
    this.bind();
  }

  bind() {
    this.bannerBtn.onclick = () => this.pane.setChatPref('term');
    this.log.addEventListener('wheel', e => {
      if (e.deltaY < 0 && this.log.scrollHeight > this.log.clientHeight) this._userScrolledUp = true;
    }, { passive: true });
    let chatTouchY = null;
    this.log.addEventListener('touchstart', e => {
      chatTouchY = e.touches.length === 1 ? e.touches[0].clientY : null;
    }, { passive: true });
    this.log.addEventListener('touchmove', e => {
      if (chatTouchY === null || e.touches.length !== 1) return;
      const y = e.touches[0].clientY;
      if (y - chatTouchY > 2 && this.log.scrollHeight > this.log.clientHeight) this._userScrolledUp = true;
      chatTouchY = y;
    }, { passive: true });
    this.log.addEventListener('scroll', () => {
      const dist = this.log.scrollHeight - this.log.scrollTop - this.log.clientHeight;
      // Check bottom proximity before downward delta so layout shrink clamping stays pinned.
      if (dist <= 1) {
        this._userScrolledUp = false;
      } else if (!this._suppressScrollDetect && this.log.scrollTop < this._lastScrollTop) {
        this._userScrolledUp = true;
      }
      this._lastScrollTop = this.log.scrollTop;
      this.pane?.updateLatestBtn?.(!this.atEnd());
    });
    if (typeof ResizeObserver !== 'undefined') {
      this._logResizeObserver = new ResizeObserver(() => this._keepPinnedOrSyncLatest());
      this._logResizeObserver.observe(this.log);
    }
    if (typeof document !== 'undefined' && document.fonts?.ready?.then) {
      document.fonts.ready.then(() => this._keepPinnedOrSyncLatest());
    }
    this.log.addEventListener('click', e => {
      const fileBtn = e.target.closest('.file-url-link');
      if (fileBtn && fileBtn.dataset.fileUrl) { this.openLocalFile(fileBtn.dataset.fileUrl); return; }
      const docBtn = e.target.closest('.doc-link');
      if (docBtn && docBtn.dataset.docPath) { this.openViewer(docBtn.dataset.docPath); return; }
      const thumb = e.target.closest('.chat-thumb');
      if (thumb) { this.openImage(thumb); return; }
      const codeCopy = e.target.closest('.chat-code-copy');
      if (codeCopy) {
        if (codeCopy.dataset.code) copyText(codeCopy.dataset.code).then(ok => { if (ok) this.pane.toast(); });
        return;
      }
      const copy = e.target.closest('.chat-copy');
      if (copy) this.copyTurn(copy);
    });
    this.log.addEventListener('mouseup', e => {
      if (e.target.closest('button, a, input, textarea, select')) return;
      const sel = window.getSelection?.();
      if (!sel || sel.isCollapsed) return;
      const txt = sel.toString().trim();
      if (!txt) return;
      copyText(txt).then(ok => { if (ok) this.pane?.toast?.(); });
    });
    this.viewerToggle.onclick = () => {
      this.viewerMode = this.viewerMode === 'rendered' ? 'source' : 'rendered';
      this.renderViewer();
    };
    this.viewerClose.onclick = () => this.closeViewer();
    this.modelPill.onclick = () => this.toggleModelPopup();
    this.effortPill.onclick = () => this.toggleEffortPopup();
    this.planBtn.onclick = () => {
      this.planMode = !this.planMode;
      this.planBtn.setAttribute('aria-pressed', String(this.planMode));
    };
    this.stopBtn.onclick = () => this.abortTurn();
    this.attach.onclick = () => this.file.click();
    this.refBtn.onclick = () => this.insertPrefix('@');
    this.cmdBtn.onclick = () => {
      if (!this.input.value.startsWith('/')) this.input.value = `/${this.input.value}`;
      this.autosize();
      this.updateSlashMenu();
      if (!this.pane?.hasForeignFocus?.()) this.input.focus({ preventScroll: true });
    };
    this.file.onchange = () => { this.addFiles([...this.file.files]); this.file.value = ''; };
    this.secretRedactBtn.onclick = () => this.resolveSecretGuard('redact');
    this.secretCancelBtn.onclick = () => this.resolveSecretGuard('cancel');
    this.secretProceedBtn.onclick = () => this.resolveSecretGuard('proceed');
    this.input.addEventListener('paste', e => {
      const files = [...(e.clipboardData?.items || [])].filter(i => i.kind === 'file')
        .map(i => i.getAsFile()).filter(Boolean);
      if (files.length) {
        e.preventDefault();
        if (files.every(f => f.type?.startsWith('image/'))) this.addImages(files);
        else this.addFiles(files);
        return;
      }
      const text = e.clipboardData?.getData?.('text/plain') || '';
      if (!text) return;
      const bypassLarge = this._rawPasteBypassUntil > Date.now();
      this._rawPasteBypassUntil = 0;
      const isLarge = utf8ByteLength(text) > LARGE_PASTE_BYTES;
      const labels = detectSecrets(text);
      if (labels.length) {
        e.preventDefault();
        this.showSecretGuard({ kind: 'paste', text, labels, isLarge, bypassLarge });
        return;
      }
      if (isLarge && !bypassLarge) {
        e.preventDefault();
        this.attachLargePaste(text);
      }
    });
    this.input.addEventListener('input', () => {
      this._historyIdx = -1;
      if (!this.input.value) this._secretTainted = false;
      this.autosize();
      this.updateSlashMenu();
    });
    this.input.addEventListener('keydown', e => {
      if ((e.ctrlKey || e.metaKey) && e.shiftKey && String(e.key).toLowerCase() === 'v') {
        this._rawPasteBypassUntil = Date.now() + 1000;
        return;
      }
      if (!this.slashMenu.hidden && this.slashItems.length) {
        if (e.key === 'ArrowDown') { e.preventDefault(); this.moveSlash(1); return; }
        if (e.key === 'ArrowUp') { e.preventDefault(); this.moveSlash(-1); return; }
        if (e.key === 'Tab' || (e.key === 'Enter' && !e.shiftKey && !e.isComposing)) {
          e.preventDefault();
          this.pickSlash(this.slashIndex);
          return;
        }
        if (e.key === 'Escape') { e.preventDefault(); this.hideSlashMenu(); return; }
      }
      if (!e.shiftKey && !e.altKey && !e.ctrlKey && !e.metaKey && !e.isComposing) {
        if (e.key === 'ArrowUp' && (this.input.value === '' || this._historyIdx >= 0)) {
          const hist = PromptHistory.load(this.room);
          if (hist.length) {
            e.preventDefault();
            if (this._historyIdx === -1) {
              this._historyDraft = this.input.value;
              this._historyIdx = hist.length - 1;
            } else if (this._historyIdx > 0) {
              this._historyIdx -= 1;
            }
            this.input.value = hist[this._historyIdx];
            this.autosize();
            if (typeof this.input.setSelectionRange === 'function') {
              const end = this.input.value.length;
              this.input.setSelectionRange(end, end);
            }
            return;
          }
        } else if (e.key === 'ArrowDown' && this._historyIdx >= 0) {
          const hist = PromptHistory.load(this.room);
          e.preventDefault();
          if (this._historyIdx < hist.length - 1) {
            this._historyIdx += 1;
            this.input.value = hist[this._historyIdx] ?? '';
          } else {
            this._historyIdx = -1;
            this.input.value = this._historyDraft;
            this._historyDraft = '';
          }
          this.autosize();
          if (typeof this.input.setSelectionRange === 'function') {
            const end = this.input.value.length;
            this.input.setSelectionRange(end, end);
          }
          return;
        }
      }
      if (e.key === 'Escape' && !this.secretWarn.hidden) {
        e.preventDefault();
        this.resolveSecretGuard('cancel');
        return;
      }
      if (e.key === 'Escape' && !this.input.value && this.openTurn) {
        e.preventDefault();
        this.abortTurn();
        return;
      }
      if (e.key !== 'Enter' || e.shiftKey || e.altKey || e.isComposing || e.keyCode === 229 || isMobile()) return;
      e.preventDefault();
      this.form.requestSubmit();
    });
    this.form.addEventListener('submit', e => { e.preventDefault(); this.submit(); });
  }

  autosize() {
    this.input.style.height = 'auto';
    this.input.style.height = `${Math.min(this.input.scrollHeight, 200)}px`;
  }

  showComposerNote(msg) {
    this.composerNote.textContent = msg;
    this.composerNote.hidden = !msg;
    if (msg) {
      clearTimeout(this._noteTimer);
      this._noteTimer = setTimeout(() => { this.composerNote.hidden = true; }, 4500);
    }
  }

  _insertDroppedPaths(paths) {
    if (!paths.length) return;
    const v = this.input.value;
    this.input.value = (v && !/\s$/.test(v) ? `${v} ` : v) + paths.join(' ');
    this.autosize();
    if (!this.pane?.hasForeignFocus?.()) this.input.focus({ preventScroll: true });
  }

  async addImages(files) {
    const valid = [];
    const skipped = [];
    for (const f of files || []) {
      if (f.size > MAX_IMAGE_BYTES) { skipped.push(`${f.name || 'image'}: over 10MB`); continue; }
      if (valid.length >= MAX_PASTE_IMAGES) { skipped.push(`max ${MAX_PASTE_IMAGES} images`); break; }
      valid.push(f);
    }
    if (skipped.length) this.showComposerNote(`Image limit (${skipped.join(', ')})`);
    if (!valid.length) return;
    const paths = await this.pane.uploadImages(valid);
    this._insertDroppedPaths(paths);
  }

  async addFiles(files) {
    const valid = [];
    const skipped = [];
    for (const f of files || []) {
      if (f.size === 0) { skipped.push(`${f.name || 'file'}: empty file`); continue; }
      if (f.size > MAX_DROP_BYTES) { skipped.push(`${f.name || 'file'}: over 50MB`); continue; }
      if (valid.length >= MAX_DROP_FILES) { skipped.push(`max ${MAX_DROP_FILES} files`); break; }
      valid.push(f);
    }
    if (skipped.length) this.showComposerNote(`File limit (${skipped.join(', ')})`);
    if (!valid.length) return;
    const paths = await this.pane.uploadDroppedFiles(valid, false);
    this._insertDroppedPaths(paths);
  }

  showSecretGuard(pending) {
    this._pendingSecret = pending;
    const isSend = pending.kind === 'submit';
    const largeHint = pending.isLarge && !pending.bypassLarge ? ' (>32 KiB: will attach as .txt)' : '';
    const actionWord = isSend ? 'Send anyway?' : 'Insert anyway?';
    this.secretWarnText.textContent = `Possible secret detected (${pending.labels.join(', ')}). ${actionWord}${largeHint}`;
    this.secretRedactBtn.textContent = isSend ? 'Redact & Send' : 'Redact & Insert';
    this.secretProceedBtn.textContent = isSend ? 'Send anyway' : 'Proceed';
    this.secretWarn.hidden = false;
  }

  hideSecretGuard() {
    this._pendingSecret = null;
    if (this.secretWarn) this.secretWarn.hidden = true;
  }

  _insertTextAtCursor(text) {
    const start = typeof this.input.selectionStart === 'number' ? this.input.selectionStart : this.input.value.length;
    const end = typeof this.input.selectionEnd === 'number' ? this.input.selectionEnd : start;
    const v = this.input.value;
    this.input.value = v.slice(0, start) + text + v.slice(end);
    const caret = start + text.length;
    if (typeof this.input.setSelectionRange === 'function') this.input.setSelectionRange(caret, caret);
    this._historyIdx = -1;
    this.autosize();
    this.updateSlashMenu();
    if (!this.pane?.hasForeignFocus?.()) this.input.focus({ preventScroll: true });
  }

  async attachLargePaste(text) {
    const bytes = utf8ByteLength(text);
    const d = new Date();
    const pad = n => String(n).padStart(2, '0');
    const stamp = `${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}-${pad(d.getHours())}${pad(d.getMinutes())}${pad(d.getSeconds())}`;
    const name = `pasted-${stamp}.txt`;
    const file = new File([text], name, { type: 'text/plain' });
    this.showComposerNote(`Large paste (${Math.ceil(bytes / 1024)} KiB) attached as ${name}`);
    await this.addFiles([file]);
  }

  async resolveSecretGuard(choice) {
    const pending = this._pendingSecret;
    this.hideSecretGuard();
    if (!pending || choice === 'cancel') return;
    if (pending.kind === 'paste') {
      if (choice === 'redact') {
        const safe = redactSecrets(pending.text);
        if (utf8ByteLength(safe) > LARGE_PASTE_BYTES && !pending.bypassLarge) await this.attachLargePaste(safe);
        else this._insertTextAtCursor(safe);
      } else if (choice === 'proceed') {
        // Keep history tainted even if the user later edits or sends this prompt.
        this._secretTainted = true;
        if (pending.isLarge && !pending.bypassLarge) await this.attachLargePaste(pending.text);
        else this._insertTextAtCursor(pending.text);
      }
      return;
    }
    if (pending.kind === 'submit') {
      if (choice === 'redact') {
        this.input.value = redactSecrets(this.input.value);
        this._secretTainted = false;
        this.autosize();
        await this.submit({ bypassSecretPrompt: true });
      } else if (choice === 'proceed') {
        this._secretTainted = true;
        await this.submit({ bypassSecretPrompt: true });
      }
    }
  }

  async submit(opts = {}) {
    const raw = this.input.value.trim();
    if (!raw || !this.room) return;
    const text = this.planMode && !raw.startsWith('/') && !raw.startsWith('!') ? `/plan ${raw}` : raw;
    const detected = detectSecrets(text);
    if (!opts.bypassSecretPrompt && detected.length && !this._secretTainted) {
      this.showSecretGuard({ kind: 'submit', text, labels: detected, isLarge: false, bypassLarge: false });
      return;
    }
    const hasSecret = Boolean(this._secretTainted || detected.length > 0);
    this.hideSlashMenu();
    this.hideComposerPopup();
    this.hideSecretGuard();
    if (this.shouldDeferFollowup()) {
      this.enqueueFollowup(text);
      if (!hasSecret) PromptHistory.push(this.room, text);
      this._historyIdx = -1;
      this._historyDraft = '';
      this._secretTainted = false;
      if (this.planMode) {
        this.planMode = false;
        this.planBtn.setAttribute('aria-pressed', 'false');
      }
      this.input.value = '';
      this.autosize();
      this.scrollToEnd();
      return;
    }
    const wasOpenTurn = this.openTurn;
    this.sendBtn.disabled = true;
    const ok = await this.pane.submitChat(text);
    this.sendBtn.disabled = false;
    if (ok) {
      if (!hasSecret) PromptHistory.push(this.room, text);
      this._historyIdx = -1;
      this._historyDraft = '';
      this._secretTainted = false;
      if (this.planMode) {
        this.planMode = false;
        this.planBtn.setAttribute('aria-pressed', 'false');
      }
      if (wasOpenTurn) this.trackSentFollowup(text);
      else this._awaitingTurnStart = true;
      this.syncThinkingIndicator();
      this.input.value = '';
      this.autosize();
      this.scrollToEnd();
    }
  }

  consumePendingDraft(room) {
    if (!room) return;
    const key = 'roomdeck-draft:' + room;
    let draft = '';
    try { draft = sessionStorage.getItem(key) || ''; } catch { return; }
    if (!draft) return;
    if (this.input && !this.input.value.trim()) {
      this.input.value = draft;
      if (typeof this.autosize === 'function') this.autosize();
      else {
        this.input.style.height = 'auto';
        this.input.style.height = Math.min(200, this.input.scrollHeight) + 'px';
      }
      try { sessionStorage.removeItem(key); } catch {}
    }
  }

  open(room) {
    if (this.room === room && this.source) return;
    this.close();
    this.room = room;
    this.cli = null;
    this.model = '';
    this.effort = '';
    this.permissionMode = '';
    this.pickerSeq = 0;
    this.contextUsage = null;
    this.openTurn = false;
    this.roomState = '';
    this.needsTerminal = false;
    this._awaitingTurnStart = false;
    this.unbound = false;
    this.input.setAttribute('aria-label', `Message to ${room}`);
    this.consumePendingDraft(room);
    this.clear();
    const embedRef = (() => {
      try {
        const sp = new URLSearchParams(location.search);
        return sp.get('embed') === 'room' ? (sp.get('ref') || '') : '';
      } catch {
        return '';
      }
    })();
    const refQuery = embedRef ? `&ref=${encodeURIComponent(embedRef)}` : '';
    const source = new EventSource(`api/chat/stream?room=${encodeURIComponent(room)}${refQuery}`);
    source.addEventListener('gone', () => {
      this.cli = null;
      this.openTurn = false;
      this.roomState = '';
      this._awaitingTurnStart = false;
      this.setPendingAction(null);
      this.clearThinkingIndicator();
      if (this.input) this.input.disabled = true;
      if (this.sendBtn) this.sendBtn.disabled = true;
      if (this.body) {
        const msg = document.createElement('div');
        msg.className = 'embed-gone-banner';
        msg.textContent = 'This room was closed.';
        this.body.appendChild(msg);
      }
      source.close();
    });
    source.addEventListener('bound', e => {
      const d = JSON.parse(e.data);
      this.cli = d.cli || null;
      this.openTurn = Boolean(d.openTurn);
      if (typeof d.state === 'string') this.roomState = d.state;
      if (this.openTurn) this._awaitingTurnStart = false;
      if (d.reset) this.clear();
      this.applyMeta(d);
      this.setPendingAction(d.pendingAction || null);
      this.setUnbound(false);
      if (!this.openTurn) {
        this._awaitingTurnStart = false;
        this.settleRunningTools();
        this.settleFollowupsOnTurnEnd();
      }
      this.syncThinkingIndicator();
    });
    source.addEventListener('unbound', () => {
      this.cli = null;
      this.openTurn = false;
      this.roomState = '';
      this._awaitingTurnStart = false;
      this.setPendingAction(null);
      this.setUnbound(true);
      this.clearThinkingIndicator();
    });
    source.addEventListener('chat', e => {
      const d = JSON.parse(e.data);
      if (d.cli) this.cli = d.cli;
      if (typeof d.openTurn === 'boolean') this.openTurn = d.openTurn;
      if (typeof d.state === 'string') this.roomState = d.state;
      if (this.openTurn) this._awaitingTurnStart = false;
      this.applyMeta(d);
      if ('pendingAction' in d) this.setPendingAction(d.pendingAction || null);
      this.add(d.events || []);
      if (!this.openTurn) {
        this._awaitingTurnStart = false;
        this.settleRunningTools();
        this.settleFollowupsOnTurnEnd();
      }
      this.syncThinkingIndicator();
    });
    source.addEventListener('meta', e => {
      this.applyMeta(JSON.parse(e.data));
    });
    source.addEventListener('action', e => {
      const d = JSON.parse(e.data);
      this.setPendingAction(d.pendingAction || null);
    });
    this.source = source;
  }

  close() {
    if (this.source) { this.source.close(); this.source = null; }
    this.room = null;
    this.cli = null;
    this.model = '';
    this.effort = '';
    this.permissionMode = '';
    this.pickerSeq = 0;
    this.contextUsage = null;
    this.openTurn = false;
    this.roomState = '';
    this.needsTerminal = false;
    this._awaitingTurnStart = false;
    this.hideSlashMenu();
    this.hideSecretGuard();
    this._historyIdx = -1;
    this._historyDraft = '';
    this._secretTainted = false;
    this.closeViewer();
    this.renderMeta();
    this.setPendingAction(null);
    this.clearThinkingIndicator();
  }

  applyMeta(d) {
    if (!d) return;
    if ('model' in d) this.model = d.model || '';
    if ('effort' in d) this.effort = d.effort || '';
    if ('permissionMode' in d) this.permissionMode = d.permissionMode || '';
    if (typeof d.pickerSeq === 'number') this.pickerSeq = d.pickerSeq;
    if ('contextUsage' in d) this.contextUsage = d.contextUsage || null;
    this.renderMeta();
    if (this.pane?.pickerPending && this.cli && this.cli !== 'agy' && !this.unbound &&
        this.pickerSeq > this.pane.pickerPending.seq) {
      this.pane.pickerPending = null;
      this.pane.setChatPref('chat');
    }
  }

  renderMeta() {
    if (this.model) {
      const shortModel = formatModelLabel(this.model, this.cli);
      this.modelPill.replaceChildren(chatIcon('chip', 'ci'), document.createTextNode(shortModel), chatIcon('down', 'ci chev-sm'));
      this.modelPill.hidden = false;
      this.modelPill.title = `${this.model} — Click to switch model`;
      this.modelPill.setAttribute('aria-label', this.modelPill.title);
      this.effortPill.replaceChildren(chatIcon('lightning', 'ci'), document.createTextNode(this.effort || 'medium'), chatIcon('down', 'ci chev-sm'));
      this.effortPill.hidden = false;
      this.effortPill.title = `Reasoning effort: ${this.effort || 'medium'} — Click to switch`;
      this.effortPill.setAttribute('aria-label', this.effortPill.title);
    } else {
      this.modelPill.hidden = true;
      this.effortPill.hidden = true;
    }
    if (this.stopBtn) this.stopBtn.hidden = !this.openTurn;
    if (this.permissionMode) {
      this.modePill.textContent = `${this.permissionMode}`;
      this.modePill.title = `Permission mode: ${this.permissionMode}`;
      this.modePill.hidden = false;
    } else {
      this.modePill.hidden = true;
    }
    this.renderContextRing();
  }

  renderContextRing() {
    const u = this.contextUsage;
    if (!u || typeof u.percent !== 'number') {
      this.ctxRing.hidden = true;
      this.ctxRing.textContent = '';
      return;
    }
    this.ctxRing.hidden = false;
    const pct = Math.max(0, Math.min(100, u.percent));
    const r = 9;
    const c = 2 * Math.PI * r;
    const offset = c * (1 - pct / 100);
    const tone = pct >= 90 ? 'danger' : pct >= 70 ? 'warn' : 'ok';
    this.ctxRing.dataset.tone = tone;
    this.ctxRing.title = `Context usage: ${pct}%${u.approx ? ' (approx)' : ''}`;
    this.ctxRing.setAttribute('aria-label', this.ctxRing.title);
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('class', 'ctx-svg');
    const track = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
    track.setAttribute('cx', '12'); track.setAttribute('cy', '12'); track.setAttribute('r', String(r));
    track.setAttribute('class', 'ctx-track');
    const fill = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
    fill.setAttribute('cx', '12'); fill.setAttribute('cy', '12'); fill.setAttribute('r', String(r));
    fill.setAttribute('class', 'ctx-fill');
    fill.setAttribute('stroke-dasharray', c.toFixed(2));
    fill.setAttribute('stroke-dashoffset', offset.toFixed(2));
    svg.append(track, fill);
    const lbl = document.createElement('span');
    lbl.className = 'ctx-pct';
    lbl.textContent = `${Math.round(pct)}%`;
    this.ctxRing.replaceChildren(svg, lbl);
  }

  async launchModelPicker() {
    if (!this.room || !this.pane) return;
    const seq = this.pickerSeq;
    const cli = this.cli || '';
    if (cli !== 'agy') await this.pane.submitChat('/model');
    this.pane.startPicker({ cli, seq });
  }

  hideComposerPopup() {
    if (!this.composerPopup) return;
    this.composerPopup.hidden = true;
    this.composerPopup.textContent = '';
    this._popupKind = '';
  }

  async fetchChoices(cli) {
    const key = cli || 'claude';
    const fallbackModels = (typeof SHARED_MODEL_OPTIONS !== 'undefined' && SHARED_MODEL_OPTIONS[key]) || [];
    const fallbackEfforts = (typeof SHARED_EFFORT_OPTIONS !== 'undefined' && SHARED_EFFORT_OPTIONS[key]) || ['low', 'medium', 'high'];
    return { cli: key, models: fallbackModels, efforts: fallbackEfforts };
  }

  async toggleModelPopup() {
    if (!this.composerPopup) return;
    if (!this.composerPopup.hidden && this._popupKind === 'model') {
      this.hideComposerPopup();
      return;
    }
    this._popupKind = 'model';
    this.composerPopup.textContent = '';
    const cli = this.cli || 'claude';
    const data = await this.fetchChoices(cli);
    const presets = Array.isArray(data.models) ? data.models : [];
    for (const item of presets) {
      const m = typeof item === 'string' ? item : item.id;
      const label = typeof item === 'string' ? item : (item.label || item.id);
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'composer-popup-item' + (this.model === m ? ' active' : '');
      b.textContent = label;
      b.onclick = async () => {
        this.hideComposerPopup();
        await this.pane.submitChat(`/model ${m}`);
      };
      this.composerPopup.appendChild(b);
    }
    const sep = chatDiv('composer-popup-sep');
    const picker = document.createElement('button');
    picker.type = 'button';
    picker.className = 'composer-popup-item';
    picker.textContent = 'Open CLI picker…';
    picker.onclick = () => { this.hideComposerPopup(); this.launchModelPicker(); };
    this.composerPopup.append(sep, picker);
    this.composerPopup.hidden = false;
  }

  async toggleEffortPopup() {
    if (!this.composerPopup) return;
    if (!this.composerPopup.hidden && this._popupKind === 'effort') {
      this.hideComposerPopup();
      return;
    }
    this._popupKind = 'effort';
    this.composerPopup.textContent = '';
    const cli = this.cli || 'claude';
    const data = await this.fetchChoices(cli);
    const levels = Array.isArray(data.efforts) && data.efforts.length ? data.efforts : ['low', 'medium', 'high', 'max'];
    for (const lvl of levels) {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'composer-popup-item' + (this.effort === lvl ? ' active' : '');
      b.textContent = lvl;
      b.onclick = async () => {
        this.hideComposerPopup();
        await this.pane.submitChat(`/effort ${lvl}`);
      };
      this.composerPopup.appendChild(b);
    }
    this.composerPopup.hidden = false;
  }

  async abortTurn() {
    if (!this.room || !this.pane) return;
    const target = this.pane.captureTarget?.() || { room: this.room, sessionRef: this.pane.sessionRef };
    if (!target.room || !target.sessionRef) return;
    try {
      await fetch('api/keys', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ room: target.room, id: target.sessionRef, keys: ['Escape'] }),
      });
      this.showComposerNote('Sent interrupt (Esc)');
    } catch {
      this.showComposerNote('Failed to send interrupt');
    }
  }

  updateSlashMenu() {
    const val = this.input.value;
    if (!val.startsWith('/') || /\s/.test(val)) { this.hideSlashMenu(); return; }
    const q = val.slice(1).toLowerCase();
    const list = SLASH_COMMANDS[this.cli] || SLASH_COMMANDS.claude;
    this.slashItems = list.filter(([cmd]) => cmd.slice(1).toLowerCase().includes(q));
    if (!this.slashItems.length) { this.hideSlashMenu(); return; }
    this.slashIndex = Math.min(this.slashIndex, this.slashItems.length - 1);
    this.renderSlashMenu();
  }

  renderSlashMenu() {
    this.slashMenu.textContent = '';
    this.slashMenu.hidden = false;
    this.slashItems.forEach(([cmd, desc], idx) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = idx === this.slashIndex ? 'slash-item active' : 'slash-item';
      const c = document.createElement('span');
      c.className = 'slash-cmd';
      c.textContent = cmd;
      const d = document.createElement('span');
      d.className = 'slash-desc';
      d.textContent = desc;
      btn.append(c, d);
      btn.onclick = () => this.pickSlash(idx);
      this.slashMenu.append(btn);
    });
  }

  moveSlash(delta) {
    if (!this.slashItems.length) return;
    this.slashIndex = (this.slashIndex + delta + this.slashItems.length) % this.slashItems.length;
    this.renderSlashMenu();
  }

  pickSlash(idx) {
    const item = this.slashItems[idx];
    if (!item) return;
    this.input.value = `${item[0]} `;
    this.autosize();
    this.hideSlashMenu();
    if (!this.pane?.hasForeignFocus?.()) this.input.focus({ preventScroll: true });
  }

  hideSlashMenu() {
    this.slashMenu.hidden = true;
    this.slashMenu.textContent = '';
    this.slashItems = [];
    this.slashIndex = 0;
  }

  shouldDeferFollowup() {
    return Boolean(
      this.pendingAction ||
      this._respondingActionId ||
      (Date.now() - this._lastActionRespondedAt < 1200) ||
      (this.cli === 'agy' && this.openTurn)
    );
  }

  isBusyForFollowup() {
    return Boolean(
      this.openTurn ||
      this.pendingAction ||
      this._respondingActionId ||
      (Date.now() - this._lastActionRespondedAt < 1200)
    );
  }

  trackSentFollowup(text) {
    if (!this.pendingFollowups) this.pendingFollowups = [];
    if (!this._followupSeq) this._followupSeq = 0;
    const trimmed = String(text || '').trim();
    if (!trimmed) return null;
    if (this.pendingFollowups.some(it => it.text === trimmed && it.state !== 'unsettled')) return null;
    const item = {
      id: ++this._followupSeq,
      text: trimmed,
      state: 'sending',
      sawAiReply: false,
      timer: null,
      node: null,
      badge: null,
      resendBtn: null,
    };
    item.node = this._buildQueuedNode(item);
    this.pendingFollowups.push(item);
    this.log.append(item.node);
    item.timer = setTimeout(() => {
      if (!this.openTurn && this.pendingFollowups.includes(item) && item.state === 'sending') {
        this.markFollowupUnsettled(item);
      }
    }, 2500);
    return item;
  }

  _buildQueuedNode(item) {
    const m = chatDiv('cmsg me queued');
    m.dataset.n = '1';
    m.dataset.qtext = item.text;
    const bubble = chatDiv('bubble-body');
    const badge = document.createElement('span');
    badge.className = 'queued-badge';
    badge.textContent = 'Queued';
    bubble.append(badge);
    chatText(bubble, item.text);
    const acts = chatDiv('queued-actions');
    const resendBtn = document.createElement('button');
    resendBtn.type = 'button';
    resendBtn.className = 'queued-btn resend';
    resendBtn.textContent = 'Resend';
    resendBtn.hidden = true;
    resendBtn.onclick = () => this.resendFollowup(item.id);
    const cancelBtn = document.createElement('button');
    cancelBtn.type = 'button';
    cancelBtn.className = 'queued-btn cancel';
    cancelBtn.textContent = 'Cancel';
    cancelBtn.onclick = () => this.removeFollowup(item.id);
    acts.append(resendBtn, cancelBtn);
    m.append(bubble, acts);
    item.badge = badge;
    item.resendBtn = resendBtn;
    return m;
  }

  enqueueFollowup(text) {
    if (!this.pendingFollowups) this.pendingFollowups = [];
    if (!this._followupSeq) this._followupSeq = 0;
    const trimmed = String(text || '').trim();
    if (!trimmed) return null;
    if (this.pendingFollowups.some(it => it.text === trimmed && it.state !== 'unsettled')) return null;
    const item = {
      id: ++this._followupSeq,
      text: trimmed,
      state: 'queued',
      sawAiReply: false,
      timer: null,
      node: null,
      badge: null,
      resendBtn: null,
    };
    item.node = this._buildQueuedNode(item);
    this.pendingFollowups.push(item);
    this.log.append(item.node);
    this.scheduleFollowupFlush(400);
    return item;
  }

  // Queued entries read back from the CLI log are display-only: the CLI already holds them,
  // so sending them again would replay old prompts into the room on every reload.
  addQueuedBubble(text) {
    if (!this.pendingFollowups) this.pendingFollowups = [];
    if (!this._followupSeq) this._followupSeq = 0;
    const trimmed = String(text || '').trim();
    if (!trimmed) return;
    if (this.pendingFollowups.some(it => it.text === trimmed && it.state !== 'unsettled')) return;
    const item = {
      id: ++this._followupSeq,
      text: trimmed,
      state: 'logged',
      sawAiReply: false,
      timer: null,
      node: null,
      badge: null,
      resendBtn: null,
    };
    item.node = this._buildQueuedNode(item);
    item.node.querySelector('.queued-actions')?.remove();
    this.pendingFollowups.push(item);
    this.log.append(item.node);
  }

  removeFollowup(id) {
    const idx = this.pendingFollowups.findIndex(it => it.id === id);
    if (idx < 0) return;
    const [item] = this.pendingFollowups.splice(idx, 1);
    if (item.timer) clearTimeout(item.timer);
    if (item.node) item.node.remove();
  }

  markFollowupUnsettled(item) {
    if (!item || !this.pendingFollowups.includes(item)) return;
    if (item.timer) { clearTimeout(item.timer); item.timer = null; }
    item.state = 'unsettled';
    if (item.node) item.node.classList.add('is-unsettled');
    if (item.badge) {
      item.badge.textContent = 'Unconfirmed';
      item.badge.classList.add('is-unsettled');
    }
    if (item.resendBtn) item.resendBtn.hidden = false;
  }

  async resendFollowup(id) {
    const item = this.pendingFollowups.find(it => it.id === id);
    if (!item) return;
    if (item.timer) { clearTimeout(item.timer); item.timer = null; }
    item.state = 'queued';
    item.sawAiReply = false;
    if (item.node) item.node.classList.remove('is-unsettled');
    if (item.badge) {
      item.badge.textContent = 'Queued';
      item.badge.classList.remove('is-unsettled');
    }
    if (item.resendBtn) item.resendBtn.hidden = true;
    await this.flushFollowups();
  }

  scheduleFollowupFlush(delayMs = 300) {
    if (this._actionCooldownTimer) clearTimeout(this._actionCooldownTimer);
    this._actionCooldownTimer = setTimeout(() => {
      this._actionCooldownTimer = null;
      this.flushFollowups();
    }, delayMs);
  }

  async flushFollowups() {
    if (this._flushingFollowups || !this.room || !this.pane?.submitChat) return;
    const next = this.pendingFollowups.find(it => it.state === 'queued');
    if (!next) return;
    if (this.isBusyForFollowup()) {
      if (!this.openTurn && !this.pendingAction && !this._respondingActionId) {
        const wait = Math.max(100, 1200 - (Date.now() - this._lastActionRespondedAt));
        this.scheduleFollowupFlush(wait);
      }
      return;
    }
    this._flushingFollowups = true;
    next.state = 'sending';
    if (next.badge) next.badge.textContent = 'Sending…';
    let ok = false;
    try {
      ok = await this.pane.submitChat(next.text);
    } catch {
      ok = false;
    } finally {
      this._flushingFollowups = false;
    }
    if (!this.pendingFollowups.includes(next)) return;
    if (!ok) {
      this.markFollowupUnsettled(next);
      return;
    }
    next.timer = setTimeout(() => {
      if (!this.openTurn && this.pendingFollowups.includes(next) && next.state === 'sending') {
        this.markFollowupUnsettled(next);
      }
    }, 2500);
  }

  settleFollowupsOnTurnEnd() {
    for (const item of [...this.pendingFollowups]) {
      if (item.state === 'sending' && item.sawAiReply) {
        this.markFollowupUnsettled(item);
      }
    }
    if (this.pendingFollowups.some(it => it.state === 'queued')) {
      this.flushFollowups();
    }
  }

  resolveQueuedBubble(text) {
    if (!this.pendingFollowups?.length) return;
    const norm = String(text || '').trim();
    const stripPlan = s => s.replace(/^\/plan\s+/, '').trim();
    const idx = this.pendingFollowups.findIndex(it => {
      const q = it.text.trim();
      return q === norm || stripPlan(q) === stripPlan(norm);
    });
    if (idx < 0) return;
    const [item] = this.pendingFollowups.splice(idx, 1);
    if (item.timer) clearTimeout(item.timer);
    if (item.node) item.node.remove();
  }

  shouldShowThinking() {
    if (this.unbound) return false;
    if (this.pendingAction || this.needsTerminal) return false;
    return Boolean(this.openTurn || this.roomState === 'working' || this._awaitingTurnStart);
  }

  syncThinkingIndicator(opts = {}) {
    if (this.shouldShowThinking()) this.showThinkingIndicator(opts);
    else this.clearThinkingIndicator();
  }

  setRoomState(state) {
    const prev = this.roomState;
    const next = typeof state === 'string' ? state : '';
    if (prev === 'working' && next && next !== 'working') {
      this._awaitingTurnStart = false;
      if (next === 'idle') this.openTurn = false;
    } else if (next === 'approval') {
      this._awaitingTurnStart = false;
    }
    this.roomState = next;
    this.syncThinkingIndicator();
  }

  showThinkingIndicator({ scrollIfAtEnd = true } = {}) {
    const stick = scrollIfAtEnd && this.atEnd();
    let el = this._thinkingNode;
    if (!el) {
      el = createThinkingIndicator();
      this._thinkingNode = el;
    }
    if (el.parentElement !== this.log || this.log.lastElementChild !== el) {
      if (el.parentElement === this.log) el.remove();
      this.log.append(el);
    }
    if (stick) this.scrollToEnd();
  }

  clearThinkingIndicator() {
    if (this._thinkingNode) {
      this._thinkingNode.remove();
      this._thinkingNode = null;
    }
  }

  clearProvisionalAsk() {
    if (this._provisionalAskNode) {
      this._provisionalAskNode.remove();
      this._provisionalAskNode = null;
    }
  }

  addActionAnsweredBubble(label, action = null) {
    if (!label) return;
    this.clearProvisionalAsk();
    const targetBody = (this.turn && this.turnBody && this.turnBody.parentElement === this.turn) ? this.turnBody : null;
    if (targetBody) {
      const m = chatDiv('ask-history-blk action-answered is-provisional');
      const head = chatDiv('ask-history-head');
      const st = document.createElement('span');
      st.className = 'ask-history-st';
      st.append(chatIcon('ok', 'ci'));
      const qText = action?.questions?.[0]?.question || 'Question';
      head.append(st, chatDiv('ask-history-q', qText));
      const ansRow = chatDiv('ask-history-answer');
      const badge = document.createElement('span');
      badge.className = 'answered-badge';
      badge.textContent = 'Answered';
      const txt = document.createElement('span');
      txt.className = 'ask-history-ans-text';
      txt.textContent = label;
      ansRow.append(badge, txt);
      m.append(head, ansRow);
      this._provisionalAskNode = m;
      targetBody.append(m);
      return;
    }
    const m = chatDiv('cmsg me action-answered is-provisional');
    m.dataset.n = '1';
    const bubble = chatDiv('bubble-body');
    const badge = document.createElement('span');
    badge.className = 'answered-badge';
    badge.textContent = 'Answered';
    bubble.append(badge);
    chatText(bubble, label);
    m.append(bubble);
    this._provisionalAskNode = m;
    this.log.append(m);
  }

  async openLocalFile(fileUrl) {
    try {
      const r = await fetch('api/open-file', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url: fileUrl }),
      });
      if (!r.ok) {
        const d = await r.json().catch(() => ({}));
        this.showComposerNote(d.error || 'Could not open file');
      }
    } catch {
      this.showComposerNote('Could not open file');
    }
  }

  async openViewer(path) {
    if (!this.room) return;
    this.viewer.hidden = false;
    this.node.classList.add('has-viewer');
    this.viewerTitle.textContent = path.split('/').pop() || path;
    this.viewerBody.textContent = 'Loading…';
    try {
      const r = await fetch(`api/chat/file?room=${encodeURIComponent(this.room)}&path=${encodeURIComponent(path)}`);
      const d = await r.json();
      if (!r.ok) { this.viewerBody.textContent = d.error || 'Could not load file'; return; }
      this.viewerData = d;
      this.viewerMode = 'rendered';
      this.renderViewer();
    } catch {
      this.viewerBody.textContent = 'Could not load file';
    }
  }

  renderViewer() {
    const d = this.viewerData;
    if (!d) return;
    this.viewerTitle.textContent = d.name || '';
    const isSource = this.viewerMode === 'source';
    const nextLabel = isSource ? 'Switch to rendered view' : 'Switch to source view';
    this.viewerToggle.title = nextLabel;
    this.viewerToggle.setAttribute('aria-label', nextLabel);
    this.viewerToggle.classList.toggle('active', isSource);
    this.viewerBody.textContent = '';
    if (isSource) {
      const pre = document.createElement('pre');
      pre.className = 'viewer-source';
      const code = document.createElement('code');
      code.textContent = d.content || '';
      pre.append(code);
      this.viewerBody.append(pre);
      return;
    }
    if (d.ext === '.html' || d.ext === '.htm') {
      const frame = document.createElement('iframe');
      frame.className = 'viewer-frame';
      frame.setAttribute('sandbox', '');
      frame.setAttribute('referrerpolicy', 'no-referrer');
      frame.srcdoc = d.sanitizedHtml ?? '';
      this.viewerBody.append(frame);
      return;
    }
    const md = chatDiv('ctext viewer-md');
    renderMarkdown(md, d.content || '');
    this.viewerBody.append(md);
  }

  closeViewer() {
    this.viewer.hidden = true;
    this.node.classList.remove('has-viewer');
    this.viewerData = null;
    this.viewerBody.textContent = '';
  }

  insertPrefix(sym) {
    const v = this.input.value;
    this.input.value = v && !/\s$/.test(v) ? `${v} ${sym}` : `${v}${sym}`;
    this.autosize();
    if (!this.pane?.hasForeignFocus?.()) this.input.focus({ preventScroll: true });
  }

  setPendingAction(action) {
    if (action && action.id && this.answeredActionIds.has(action.id)) {
      action = null;
    }
    const prevId = this.pendingAction?.id || null;
    this.pendingAction = action || null;
    if (this.pendingAction) {
      this._awaitingTurnStart = false;
      if (this.pendingAction.id !== prevId) {
        this._actionShownAt = Date.now();
      }
    } else {
      this._actionShownAt = 0;
    }
    this.renderPendingAction();
    this.syncThinkingIndicator();
  }

  _choiceDisplayLabel(choice, text = '', clickedBtn = null) {
    if (choice === 'custom') return text || 'Other';
    if (choice === 'yes') return 'Yes';
    if (choice === 'no') return 'No';
    if (choice === 'always') return 'Always allow';
    if (choice === 'esc') return 'Cancel';
    if (clickedBtn) {
      const lbl = clickedBtn.querySelector?.('.choice-label')?.textContent?.trim();
      if (lbl) return `${choice}. ${lbl}`;
    }
    return choice;
  }

  async respondAction(actionId, choice, text = '', clickedBtn = null) {
    if (!this.room || !this.pane?.respondChatAction) return false;
    if (this._respondingActionId && this._respondingActionId === actionId) return false;
    const actKind = this.pendingAction?.kind || '';
    if (
      (actKind === 'permission_approval' || actKind === 'plan_approval') &&
      (choice === 'yes' || choice === 'always') &&
      this._actionShownAt &&
      (Date.now() - this._actionShownAt) < 500
    ) {
      this.showComposerNote('Dialog just opened — wait a moment before confirming.');
      return false;
    }
    const expectedCommand = (this.pendingAction && (this.pendingAction.command || this.pendingAction.summary)) || '';
    this._respondingActionId = actionId || '__active__';
    const controls = [...this.actionDock.querySelectorAll('button, input')];
    for (const c of controls) c.disabled = true;
    const targetBtn = clickedBtn || this.actionDock.querySelector(`[data-choice="${choice}"]`);
    if (targetBtn) targetBtn.classList.add('is-selected');
    let sendingNote = this.actionDock.querySelector('.action-sending-note');
    if (!sendingNote) {
      sendingNote = chatDiv('action-sending-note', 'Sending…');
      this.actionDock.append(sendingNote);
    }
    try {
      const res = await this.pane.respondChatAction(actionId, choice, text, expectedCommand);
      if (res && (res.ok || res.stale)) {
        if (actionId) this.answeredActionIds.add(actionId);
        this._lastActionRespondedAt = Date.now();
        const label = this._choiceDisplayLabel(choice, text, targetBtn);
        const prevAction = this.pendingAction;
        this._awaitingTurnStart = true;
        this.setPendingAction(null);
        this.addActionAnsweredBubble(label, prevAction);
        this.syncThinkingIndicator();
        this.scheduleFollowupFlush(1250);
        return true;
      } else {
        if (targetBtn) targetBtn.classList.remove('is-selected');
        if (sendingNote) sendingNote.remove();
        for (const c of controls) c.disabled = false;
        this.showComposerNote(res?.error || 'Failed to send response');
        return false;
      }
    } finally {
      this._respondingActionId = null;
    }
  }

  renderPendingAction() {
    const act = this.pendingAction;
    this.actionDock.textContent = '';
    if (!act) { this.actionDock.hidden = true; return; }
    this.actionDock.hidden = false;
    if (act.kind === 'question') {
      const qs = act.questions || [];
      const first = qs[0] || {};
      const head = chatDiv('action-head');
      head.append(chatDiv('action-title', first.question || 'Please answer the question'));
      const askRoomBtn = chatButton('chat', 'Ask in room', 'cb action-ask-room');
      askRoomBtn.onclick = () => { if (!this.pane?.hasForeignFocus?.()) this.input.focus({ preventScroll: true }); };
      head.append(askRoomBtn);
      this.actionDock.append(head);
      if (act.mode === 'choices' && Array.isArray(first.options) && first.options.length) {
        const list = chatDiv('choice-cards is-vertical');
        first.options.forEach((opt, idx) => {
          const labelText = opt.label || '';
          const isRec = /推奨|recommended|おすすめ/i.test(labelText) || /推奨|recommended|おすすめ/i.test(opt.description || '');
          const btn = document.createElement('button');
          btn.type = 'button';
          btn.className = 'choice-card' + (isRec ? ' is-rec' : '');
          const num = document.createElement('span');
          num.className = 'choice-num';
          num.textContent = String(idx + 1);
          const body = chatDiv('choice-body');
          const lblEl = chatDiv('choice-label');
          if (isRec) lblEl.append(chatIcon('star', 'ci choice-rec-star'));
          lblEl.append(labelText);
          body.append(lblEl);
          if (opt.description) body.append(chatDiv('choice-desc', opt.description));
          btn.dataset.choice = String(idx + 1);
          btn.append(num, body);
          btn.onclick = () => this.respondAction(act.id, String(idx + 1), '', btn);
          list.append(btn);
        });
        const cancelBtn = document.createElement('button');
        cancelBtn.type = 'button';
        cancelBtn.className = 'choice-card is-cancel';
        cancelBtn.dataset.choice = 'esc';
        const cancelNum = document.createElement('span');
        cancelNum.className = 'choice-num';
        cancelNum.textContent = '×';
        const cancelBody = chatDiv('choice-body');
        cancelBody.append(chatDiv('choice-label', 'Cancel question'));
        cancelBtn.append(cancelNum, cancelBody);
        cancelBtn.onclick = () => this.respondAction(act.id, 'esc', '', cancelBtn);
        list.append(cancelBtn);
        this.actionDock.append(list);
      } else {
        const bar = chatDiv('action-bar');
        const note = chatDiv('action-note', qs.length > 1 ? `${qs.length} questions pending` : 'Free-form or multi-select question');
        const termBtn = chatButton('term', 'Answer in terminal', 'cb');
        termBtn.onclick = () => this.pane.setChatPref('term');
        const cancelBtn = document.createElement('button');
        cancelBtn.type = 'button';
        cancelBtn.className = 'action-btn subtle';
        cancelBtn.dataset.choice = 'esc';
        cancelBtn.textContent = 'Cancel question';
        cancelBtn.onclick = () => this.respondAction(act.id, 'esc', '', cancelBtn);
        bar.append(note, termBtn, cancelBtn);
        this.actionDock.append(bar);
      }
      const freeRow = chatDiv('dock-free-row');
      const freeInput = document.createElement('input');
      freeInput.type = 'text';
      freeInput.className = 'dock-free-input';
      freeInput.placeholder = 'Other (write your own) — answer in one line without leaving chat…';
      const freeSend = chatButton('send', 'Send', 'cb send');
      const sendCustom = () => {
        const val = freeInput.value.trim();
        if (val) this.respondAction(act.id, 'custom', val);
      };
      freeSend.onclick = sendCustom;
      freeInput.addEventListener('keydown', e => {
        if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); sendCustom(); }
      });
      freeRow.append(freeInput, freeSend);
      this.actionDock.append(freeRow);
      return;
    }
    if (act.kind === 'plan_approval') {
      const head = chatDiv('action-head');
      head.append(chatDiv('action-title', act.summary || 'Approve this plan?'));
      const bar = chatDiv('action-bar');
      const yesBtn = document.createElement('button');
      yesBtn.type = 'button';
      yesBtn.className = 'action-btn primary';
      yesBtn.textContent = 'Yes';
      yesBtn.dataset.choice = 'yes';
      yesBtn.onclick = () => this.respondAction(act.id, 'yes', '', yesBtn);
      const noBtn = document.createElement('button');
      noBtn.type = 'button';
      noBtn.className = 'action-btn';
      noBtn.textContent = 'No';
      noBtn.dataset.choice = 'no';
      noBtn.onclick = () => this.respondAction(act.id, 'no', '', noBtn);
      const termBtn = chatButton('term', 'Choose in terminal', 'cb');
      termBtn.onclick = () => this.pane.setChatPref('term');
      bar.append(yesBtn, noBtn, termBtn);
      this.actionDock.append(head, bar);
      return;
    }
    if (act.kind === 'permission_approval') {
      const head = chatDiv('action-head');
      if (act.tool) {
        const pill = document.createElement('span');
        pill.className = 'action-tool-pill';
        pill.textContent = act.tool;
        head.append(pill);
      }
      head.append(chatDiv('action-title', act.summary || 'Allow this action?'));
      if (act.command && act.command !== act.summary) {
        const pre = document.createElement('pre');
        pre.className = 'action-cmd-preview';
        pre.textContent = act.command;
        this.actionDock.append(head, pre);
      } else {
        this.actionDock.append(head);
      }
      const bar = chatDiv('action-bar');
      const yesBtn = document.createElement('button');
      yesBtn.type = 'button';
      yesBtn.className = 'action-btn primary';
      yesBtn.textContent = 'Yes';
      yesBtn.dataset.choice = 'yes';
      yesBtn.onclick = () => this.respondAction(act.id, 'yes', '', yesBtn);
      const noBtn = document.createElement('button');
      noBtn.type = 'button';
      noBtn.className = 'action-btn';
      noBtn.textContent = 'No';
      noBtn.dataset.choice = 'no';
      noBtn.onclick = () => this.respondAction(act.id, 'no', '', noBtn);
      const termBtn = chatButton('term', 'Choose in terminal', 'cb');
      termBtn.onclick = () => this.pane.setChatPref('term');
      bar.append(yesBtn, noBtn, termBtn);
      this.actionDock.append(bar);
    }
  }

  setUnbound(value) {
    if (this.unbound === value) return;
    this.unbound = value;
    this.pane.applyView();
  }

  setNeedsTerminal(on) {
    this.needsTerminal = Boolean(on);
    this.banner.hidden = !on || Boolean(this.pendingAction);
    this.syncThinkingIndicator();
  }

  clear() {
    this.log.textContent = '';
    this.turn = null;
    this.toolGroup = null;
    this.tools = new Map();
    for (const item of this.pendingFollowups || []) {
      if (item.timer) clearTimeout(item.timer);
    }
    this.pendingFollowups = [];
    this.answeredActionIds?.clear?.();
    this._lastActionRespondedAt = 0;
    if (this._actionCooldownTimer) { clearTimeout(this._actionCooldownTimer); this._actionCooldownTimer = null; }
    this._awaitingTurnStart = false;
    this.roomState = '';
    this.needsTerminal = false;
    this.clearThinkingIndicator();
    this.clearProvisionalAsk();
    this.count = 0;
    this._userScrolledUp = false;
    this._lastScrollTop = 0;
    this._suppressScrollDetect = false;
    this.pane?.updateLatestBtn?.(false);
  }

  atEnd() {
    if (this._userScrolledUp) return false;
    return this.log.scrollHeight - this.log.scrollTop - this.log.clientHeight <= 48;
  }

  scrollToEnd() {
    this._userScrolledUp = false;
    this._suppressScrollDetect = true;
    this.log.scrollTop = this.log.scrollHeight;
    this._lastScrollTop = this.log.scrollTop;
    this._suppressScrollDetect = false;
    this.pane?.updateLatestBtn?.(false);
  }

  _keepPinnedOrSyncLatest() {
    if (!this.log || this.node?.hidden || !this.count) return;
    if (!this._userScrolledUp) {
      this.scrollToEnd();
    } else {
      this.pane?.updateLatestBtn?.(!this.atEnd());
    }
  }

  add(events) {
    const stick = this.atEnd() || !this.count;
    const prevScrollTop = this.log.scrollTop;
    for (const ev of events) this.addOne(ev);
    this.syncThinkingIndicator({ scrollIfAtEnd: false });
    let trimmedH = 0;
    while (this.count > CHAT_EVENT_MAX && this.log.firstChild) {
      const beforeH = this.log.scrollHeight;
      this.count -= Number(this.log.firstChild.dataset.n || 1);
      this.log.firstChild.remove();
      if (!stick) trimmedH += Math.max(0, beforeH - this.log.scrollHeight);
    }
    if (stick) {
      this.scrollToEnd();
    } else {
      const targetTop = Math.max(0, prevScrollTop - trimmedH);
      if (this.log.scrollTop !== targetTop) {
        this._suppressScrollDetect = true;
        this.log.scrollTop = targetTop;
        this._lastScrollTop = this.log.scrollTop;
        this._suppressScrollDetect = false;
      }
      if (events.length) this.pane?.updateLatestBtn?.(!this.atEnd());
    }
  }

  aiTurn(ev) {
    if (!this.turn) {
      this.turn = chatDiv('cmsg ai');
      this.turn.dataset.n = '0';
      this.toolGroup = null;
      this.aiHead = chatDiv('ai-head');
      this.aiStar = document.createElement('span');
      this.aiStar.className = 'ai-star';
      this.aiWho = document.createElement('span');
      this.aiWho.className = 'ai-who';
      this.aiTime = document.createElement('span');
      this.aiTime.className = 'meta';
      this.aiHead.append(this.aiStar, this.aiWho);
      this.turnBody = chatDiv('cbody');
      const acts = chatDiv('acts');
      const copy = chatButton('copy', 'Copy message', 'cb chat-copy');
      acts.append(this.aiTime, copy);
      this.turn.append(this.aiHead, this.turnBody, acts);
      this.log.append(this.turn);
    }
    const brand = cliBrandInfo(ev.cli || this.cli);
    if (this.aiHead) this.aiHead.className = `ai-head ${brand.cls}`;
    if (this.aiStar && this.aiStar.dataset.icon !== brand.icon) {
      this.aiStar.dataset.icon = brand.icon;
      this.aiStar.textContent = '';
      this.aiStar.append(chatIcon(brand.icon, 'ci'));
    }
    if (this.aiWho) this.aiWho.textContent = brand.label;
    if (this.aiTime) {
      const meta = formatAiFooterMeta(ev.at, ev.model || this.model);
      if (meta) this.aiTime.textContent = meta;
    }
    this.turn.dataset.n = String(Number(this.turn.dataset.n) + 1);
    return this.turnBody;
  }

  ensureToolGroup(body) {
    if (!this.toolGroup || this.toolGroup.parentElement !== body) {
      this.toolGroup = this.block('tool-group st-ok', chatIcon('ok'), ['0 steps']);
      body.append(this.toolGroup);
    }
    return this.toolGroup;
  }

  settleRunningTools() {
    const groups = new Set(this.log.querySelectorAll('.tool-group.st-run'));
    for (const item of this.log.querySelectorAll('.tool-group > .body > details.blk.st-run')) {
      item.classList.remove('st-run', 'st-ng');
      item.classList.add('st-ok');
      const st = item.querySelector(':scope > summary .st');
      if (st) st.replaceChildren(chatIcon('ok'));
      const group = item.closest('.tool-group');
      if (group) groups.add(group);
    }
    for (const item of this.log.querySelectorAll('details.blk.bang-blk.st-run')) {
      item.classList.remove('st-run', 'st-ng');
      item.classList.add('st-ok');
      const st = item.querySelector(':scope > summary .st');
      if (st) st.replaceChildren(chatIcon('ok'));
    }
    for (const group of groups) this.updateToolGroup(group);
  }

  updateToolGroup(group) {
    if (!group) return;
    const items = [...group.querySelectorAll('.body > details.blk')];
    const n = items.length;
    const lbl = group.querySelector(':scope > summary .lbl');
    const stepText = `${n} ${n === 1 ? 'step' : 'steps'}`;
    if (lbl) lbl.textContent = stepText;
    const running = items.filter(el => el.classList.contains('st-run'));
    const hasRun = running.length > 0;
    const hasNg = items.some(el => el.classList.contains('st-ng'));
    const state = hasRun ? 'run' : hasNg ? 'ng' : 'ok';
    const statusKey = hasRun ? 'working' : hasNg ? 'error' : 'done';
    const statusTitle = hasRun ? `Working (${stepText})` : hasNg ? `Error (${stepText})` : `Done (${stepText})`;
    group.classList.remove('st-run', 'st-ok', 'st-ng');
    group.classList.add(`st-${state}`);
    group.dataset.status = statusKey;
    const summary = group.querySelector(':scope > summary');
    if (summary) {
      summary.title = statusTitle;
      summary.setAttribute('aria-label', statusTitle);
    }
    const st = group.querySelector(':scope > summary .st');
    if (st) st.replaceChildren(chatIcon(state));
    let liveBox = group.querySelector(':scope > .tool-live-8');
    if (hasRun) {
      const activeTool = running[running.length - 1];
      const titleText = activeTool.querySelector('summary .lbl')?.textContent || '';
      const bodyText = activeTool.querySelector('.body')?.textContent || '';
      const lines = [titleText ? `> ${titleText}` : '', ...bodyText.split('\n').filter(Boolean)].filter(Boolean).slice(-8);
      let pre = liveBox?.querySelector('.tool-live-lines');
      let foot = liveBox?.querySelector('.tool-live-foot');
      if (!liveBox || !pre || !foot) {
        if (!liveBox) {
          liveBox = chatDiv('tool-live-8');
          group.append(liveBox);
        } else {
          liveBox.textContent = '';
        }
        pre = chatDiv('tool-live-lines');
        foot = chatDiv('tool-live-foot');
        foot.append(createThinkingIndicator({ extraClass: 'is-inline' }));
        liveBox.append(pre, foot);
      }
      const nextText = lines.join('\n');
      if (pre.textContent !== nextText) pre.textContent = nextText;
    } else if (liveBox) {
      liveBox.remove();
    }
  }

  block(cls, icon, label, open = false) {
    const d = document.createElement('details');
    d.className = `blk ${cls}`;
    d.open = open;
    const s = document.createElement('summary');
    const st = document.createElement('span');
    st.className = 'st';
    st.append(icon);
    const lbl = document.createElement('span');
    lbl.className = 'lbl';
    lbl.append(...label);
    s.append(st, lbl, chatIcon('chev', 'ci chev'));
    const body = chatDiv('body');
    d.append(s, body);
    return d;
  }

  addOne(ev) {
    this.count += 1;
    if (ev.kind === 'picker_done') {
      return;
    }
    if (ev.kind === 'queued') {
      this.addQueuedBubble(ev.text || '');
      return;
    }
    if (ev.kind === 'user') {
      this.settleRunningTools();
      this.clearProvisionalAsk();
      this.resolveQueuedBubble(ev.text || '');
      this.turn = null;
      this.toolGroup = null;
      const m = chatDiv('cmsg me');
      m.dataset.n = '1';
      const bubble = chatDiv('bubble-body');
      chatText(bubble, ev.text);
      const meta = document.createElement('span');
      meta.className = 'meta';
      meta.textContent = chatTime(ev.at);
      m.append(bubble, meta);
      this.log.append(m);
      return;
    }
    if (ev.kind === 'status') {
      this.settleRunningTools();
      this.turn = null;
      this.toolGroup = null;
      const label = ev.status === 'compacted' ? '― Conversation compacted ―' : `― ${ev.text || 'Error'} ―`;
      const s = chatDiv('chat-status', label);
      s.dataset.n = '1';
      this.log.append(s);
      return;
    }
    const body = this.aiTurn(ev);
    if (ev.kind === 'assistant') {
      if (!this.openTurn) this._awaitingTurnStart = false;
      for (const item of this.pendingFollowups) {
        if (item.state === 'sending') item.sawAiReply = true;
      }
      this.settleRunningTools();
      this.clearProvisionalAsk();
      this.toolGroup = null;
      for (const prev of body.querySelectorAll('.chat-final-result, .chat-final-input, .chat-final-failed')) {
        prev.classList.remove('chat-final-result', 'chat-final-input', 'chat-final-failed');
      }
      const box = chatDiv('ctext');
      box.dataset.raw = ev.text;
      renderMarkdown(box, ev.text);
      const lastLine = [...box.querySelectorAll('.chat-line')].pop();
      if (lastLine) {
        const t = lastLine.textContent.trim();
        if (/^result:/i.test(t)) lastLine.classList.add('chat-final-result');
        else if (/^needs input:/i.test(t)) lastLine.classList.add('chat-final-input');
        else if (/^failed:/i.test(t)) lastLine.classList.add('chat-final-failed');
      }
      body.append(box);
    } else if (ev.kind === 'ask_history') {
      this.settleRunningTools();
      this.toolGroup = null;
      const node = buildAskHistoryNode(ev);
      if (this._provisionalAskNode && this._provisionalAskNode.parentElement === body) {
        this._provisionalAskNode.replaceWith(node);
        this._provisionalAskNode = null;
      } else {
        this.clearProvisionalAsk();
        body.append(node);
      }
    } else if (ev.kind === 'thinking') {
      const group = this.ensureToolGroup(body);
      const d = this.block('think st-ok', chatIcon('think'), ['Reasoning']);
      d.querySelector('.body').textContent = ev.text;
      group.querySelector(':scope > .body').append(d);
      this.updateToolGroup(group);
    } else if (ev.kind === 'tool') {
      const isBang = ev.name === '!';
      const code = document.createElement('code');
      code.textContent = ev.name;
      const labelParts = [code, ev.summary ? ` ${ev.summary}` : ''];
      const diff = toolDiffStats(ev);
      if (diff) labelParts.push(' ', makeDiffBadge(diff.add, diff.del));
      const d = this.block(isBang ? 'tool bang-blk st-run' : 'tool st-run', chatIcon('run'), labelParts, isBang);
      if (!isBang) {
        const pre = document.createElement('pre');
        pre.textContent = Object.entries(ev.args || {}).map(([k, v]) => `${k}: ${typeof v === 'string' ? v : JSON.stringify(v)}`).join('\n');
        d.querySelector('.body').append(pre);
      }
      if (ev.id) this.tools.set(ev.id, d);
      if (isBang) {
        this.toolGroup = null;
        body.append(d);
      } else {
        const group = this.ensureToolGroup(body);
        group.querySelector(':scope > .body').append(d);
        this.updateToolGroup(group);
      }
    } else if (ev.kind === 'result') {
      const isBang = ev.name === '!';
      let d = ev.id && this.tools.get(ev.id);
      if (!d) {
        const code = document.createElement('code');
        code.textContent = ev.name || 'result';
        d = this.block(isBang ? 'tool bang-blk' : 'tool', chatIcon('tool'), [code], isBang);
        if (isBang) {
          this.toolGroup = null;
          body.append(d);
        } else {
          const group = this.ensureToolGroup(body);
          group.querySelector(':scope > .body').append(d);
        }
      }
      const state = ev.status === 'error' ? 'ng' : ev.status === 'running' ? 'run' : 'ok';
      d.classList.remove('st-run', 'st-ok', 'st-ng');
      d.classList.add(`st-${state}`);
      d.querySelector('summary .st').replaceChildren(chatIcon(state));
      if (ev.text) {
        const pre = document.createElement('pre');
        pre.className = 'out';
        pre.textContent = ev.text;
        d.querySelector('.body').append(pre);
      } else if (isBang && state !== 'run') {
        const pre = document.createElement('pre');
        pre.className = 'out bang-empty';
        pre.textContent = '(no output)';
        d.querySelector('.body').append(pre);
      }
      if (isBang && !this.openTurn) this._awaitingTurnStart = false;
      this.updateToolGroup(d.closest('.tool-group'));
    } else if (ev.kind === 'image' && ev.src) {
      this.settleRunningTools();
      this.toolGroup = null;
      let grid = body.lastElementChild;
      if (!grid || !grid.classList.contains('thumbs')) { grid = chatDiv('thumbs'); body.append(grid); }
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'chat-thumb';
      b.title = `Zoom ${ev.name}`;
      b.setAttribute('aria-label', `Zoom ${ev.name}`);
      b.dataset.src = ev.src;
      b.dataset.name = ev.name;
      const img = document.createElement('img');
      img.loading = 'lazy';
      img.decoding = 'async';
      img.alt = ev.name;
      img.src = ev.src;
      img.onload = () => { if (this.atEnd()) this.scrollToEnd(); };
      const z = document.createElement('span');
      z.className = 'zoom';
      z.append(chatIcon('zoom'));
      b.append(img, z);
      grid.append(b);
    }
  }

  openImage(thumb) {
    const all = [...this.log.querySelectorAll('.chat-thumb')];
    const list = all.map(t => ({ src: t.dataset.src, name: t.dataset.name }));
    if (!ChatView.lightbox) ChatView.lightbox = new ChatLightbox();
    ChatView.lightbox.open(list, all.indexOf(thumb));
  }

  async copyTurn(btn) {
    const turn = btn.closest('.cmsg');
    const text = [...turn.querySelectorAll('.ctext')].map(n => n.dataset.raw ?? n.textContent).join('\n\n');
    if (text && await copyText(text)) this.pane.toast();
  }
}
