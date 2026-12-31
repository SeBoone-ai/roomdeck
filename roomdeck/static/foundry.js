'use strict';

(() => {
  const $ = id => document.getElementById(id);
  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  };
  const KB_COLS = [
    ['open', 'Open'],
    ['doing', 'Doing'],
    ['waiting', 'Waiting'],
    ['needs_you', 'Needs you'],
    ['done', 'Done'],
  ];

  const loadPref = (k, fb) => { try { const v = localStorage.getItem(k); return v === null ? fb : v; } catch { return fb; } };
  const savePref = (k, v) => { try { localStorage.setItem(k, String(v)); } catch {} };

  const sp = new URLSearchParams(location.search);
  const state = {
    mode: sp.get('mode') === 'kanban' ? 'kanban' : (loadPref('fnMode', 'live') === 'kanban' ? 'kanban' : 'live'),
    projectFilter: loadPref('fnProj', ''),
    mobileCol: 'doing',
    folded: new Set(),
    data: null,
    error: '',
    answeredKeys: new Map(),
  };

  function initTheme() {
    const pick = $('fn-theme-select');
    if (!pick || !globalThis.RoomThemes) return;
    RoomThemes.fillSelect(pick, currentTheme());
    pick.onchange = () => {
      savePref('theme', pick.value);
      applyTheme(pick.value);
    };
    addEventListener('storage', ev => {
      if (ev.key !== 'theme') return;
      RoomThemes.fillSelect(pick, currentTheme());
    });
  }

  function setMode(mode) {
    state.mode = mode === 'kanban' ? 'kanban' : 'live';
    savePref('fnMode', state.mode);
    const hasBoard = !state.data || state.data.taskboard !== 'off';
    const effective = hasBoard ? state.mode : 'live';
    $('fn-mode-live').setAttribute('aria-pressed', String(effective === 'live'));
    $('fn-mode-kanban').setAttribute('aria-pressed', String(effective === 'kanban'));
    $('fn-mode-kanban').hidden = !hasBoard;
    $('fn-live').hidden = effective !== 'live';
    $('fn-kanban').hidden = effective !== 'kanban';
    if (state.data) render();
  }

  function renderBanners() {
    const box = $('fn-banners');
    box.textContent = '';
    if (state.error) box.appendChild(el('div', 'fn-banner', `Data unavailable: ${state.error}`));
    if (state.data?.taskboard === 'error') box.appendChild(el('div', 'fn-banner', 'TaskBoard could not be read; showing live rooms only.'));
    if (state.data?.flow?.more) box.appendChild(el('div', 'fn-banner', 'Showing first 200 items; column counts include all items.'));
  }

  function remindCount() {
    const list = state.data?.reminds || [];
    const now = Date.now();
    for (const [k, t] of state.answeredKeys.entries()) {
      if (now - t > 30000) state.answeredKeys.delete(k);
    }
    return list.filter(r => {
      const key = r.id || `${r.room}:${r.ref}:${r.action || ''}`;
      return !state.answeredKeys.has(key);
    }).length;
  }

  function renderBell() {
    const count = remindCount();
    const badge = $('fn-bell-count');
    badge.textContent = String(count);
    badge.classList.toggle('is-zero', count === 0);
  }

  function populateProjects() {
    const sel = $('fn-project-filter');
    const prev = state.projectFilter;
    const projects = state.data?.projects || [];
    sel.textContent = '';
    sel.appendChild(new Option('All projects', ''));
    for (const p of projects) sel.appendChild(new Option(p.name, p.id));
    sel.value = projects.some(p => p.id === prev) ? prev : '';
    if (sel.value !== prev) state.projectFilter = sel.value;
  }

  function renderKanban() {
    const box = $('fn-kanban');
    box.textContent = '';
    const flow = state.data?.flow || { nodes: [], done: [], cols: {} };
    const projects = (state.data?.projects || []).filter(p => !state.projectFilter || p.id === state.projectFilter);
    const nodes = (flow.nodes || []).filter(n => !state.projectFilter || n.project === state.projectFilter);
    const doneRows = (flow.done || []).filter(d => !state.projectFilter || d.project === state.projectFilter);

    const tabs = el('div', 'fn-kb-tabs');
    for (const [colKey, label] of KB_COLS) {
      const b = el('button', 'fn-kb-tab' + (state.mobileCol === colKey ? ' is-active' : ''), label);
      b.type = 'button';
      b.onclick = () => {
        state.mobileCol = colKey;
        renderKanban();
      };
      tabs.appendChild(b);
    }
    box.appendChild(tabs);

    const groupIds = [...new Set([...projects.map(p => p.id), ...nodes.map(n => n.project || '')])];
    if (!groupIds.length) {
      box.appendChild(el('div', 'fn-empty', 'No tasks yet.'));
      return;
    }

    for (const pid of groupIds) {
      const proj = projects.find(p => p.id === pid);
      const group = el('div', 'fn-kb-group');
      const head = el('button', 'fn-kb-group-head');
      head.type = 'button';
      const folded = state.folded.has(pid);
      head.appendChild(el('span', '', `${folded ? '▸ ' : '▾ '}${proj ? proj.name : (pid || 'Standalone')}`));
      head.onclick = () => {
        if (state.folded.has(pid)) state.folded.delete(pid);
        else state.folded.add(pid);
        renderKanban();
      };
      group.appendChild(head);

      if (!folded) {
        const colsEl = el('div', 'fn-kb-cols');
        const counts = flow.cols?.[pid] || {};
        for (const [colKey, label] of KB_COLS) {
          const colEl = el('div', 'fn-kb-col' + (state.mobileCol !== colKey ? ' is-hidden-mobile' : ''));
          const colHead = el('div', 'fn-kb-col-head');
          const cVal = counts[colKey] ?? (colKey === 'done'
            ? doneRows.filter(d => (d.project || '') === pid).length
            : nodes.filter(n => (n.project || '') === pid && n.col === colKey).length);
          colHead.append(el('span', '', label), el('span', '', String(cVal)));
          colEl.appendChild(colHead);

          const items = colKey === 'done'
            ? doneRows.filter(d => (d.project || '') === pid).map(d => ({
              id: d.id, title: d.title, project: d.project, col: 'done', lane: 'done',
              mark: d.estimated ? 'about' : '', rooms: [], due: '', late: false,
            }))
            : nodes.filter(n => (n.project || '') === pid && n.col === colKey);
          for (const n of items) {
            const card = el('button', 'fn-card' + (n.col === 'needs_you' ? ' is-needs' : n.col === 'done' ? ' is-done' : ''));
            card.type = 'button';
            card.onclick = () => FoundrySide.openNode(n, state.data, 'details');
            card.appendChild(el('div', 'fn-card-title', n.title || n.id));
            if (n.mark || n.late) {
              const meta = el('div', 'fn-card-meta');
              if (n.mark) meta.appendChild(el('span', 'fn-mark', n.mark));
              if (n.late) meta.appendChild(el('span', 'fn-mark is-late', 'Overdue'));
              card.appendChild(meta);
            }
            colEl.appendChild(card);
          }
          colsEl.appendChild(colEl);
        }
        group.appendChild(colsEl);
      }
      box.appendChild(group);
    }
  }

  function render() {
    renderBanners();
    renderBell();
    populateProjects();
    if (!state.data) return;
    $('fn-board-link').hidden = state.data.taskboard === 'off';
    const hasBoard = state.data.taskboard !== 'off';
    $('fn-mode-kanban').hidden = !hasBoard;
    const effective = hasBoard ? state.mode : 'live';
    $('fn-live').hidden = effective !== 'live';
    $('fn-kanban').hidden = effective !== 'kanban';
    FoundrySide.updateData(state.data);
    if (effective === 'live') {
      FoundryLive.render($('fn-live'), state.data, {
        projectFilter: state.projectFilter,
        onSelect: node => FoundrySide.openNode(node, state.data, 'details'),
        onOpenRoom: (name, ref) => FoundrySide.openRoom(name, ref, state.data),
      });
    } else {
      renderKanban();
    }
  }

  async function refresh() {
    try {
      const res = await fetch('api/foundry', { credentials: 'same-origin' });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
      state.data = data;
      state.error = '';
    } catch (err) {
      state.error = err.message;
    }
    render();
  }

  // Only accept answered notifications from same-origin child frames (never commands).
  window.addEventListener('message', ev => {
    if (ev.origin !== location.origin) return;
    const d = ev.data;
    if (!d || typeof d !== 'object' || d.type !== 'roomdeck:answered' || typeof d.key !== 'string') return;
    state.answeredKeys.set(d.key, Date.now());
    renderBell();
  });

  $('fn-mode-live').onclick = () => setMode('live');
  $('fn-mode-kanban').onclick = () => setMode('kanban');
  $('fn-project-filter').onchange = e => {
    state.projectFilter = e.target.value;
    savePref('fnProj', state.projectFilter);
    render();
  };
  $('fn-bell-btn').onclick = () => FoundrySide.openRemind('', state.data);

  initTheme();
  FoundrySide.bind();
  setMode(state.mode);
  refresh();
  setInterval(() => { if (!document.hidden) refresh(); }, 5000);
})();
