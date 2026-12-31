'use strict';

(() => {
  const $ = id => document.getElementById(id);
  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  };
  const DAY_MS = 86400000;
  const ROW_H = 44;

  const isPhone = () => Boolean(window.matchMedia && window.matchMedia('(max-width: 760px)').matches);
  const fmtDate = (val, isCalendar = false) => {
    if (globalThis.RoomDisplay && typeof RoomDisplay.formatDateYMD === 'function') {
      return RoomDisplay.formatDateYMD(val, { isCalendar });
    }
    return String(val || '').slice(0, 10);
  };
  const parseDay = raw => {
    if (globalThis.RoomDisplay && typeof RoomDisplay.parseCalendarDay === 'function') {
      return RoomDisplay.parseCalendarDay(raw);
    }
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(raw || '').trim());
    return m ? new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3])) : null;
  };
  const startOfDay = dt => new Date(dt.getFullYear(), dt.getMonth(), dt.getDate());

  const state = {
    projects: [],
    tasks: [],
    rooms: [],
    selectedId: '',
    selectedTask: null,
    sideOpen: false,
    sideTab: 'details',
    activeRoomKey: '',
    projectFilter: '',
    showDone: false,
    scale: isPhone() ? 'week' : (loadPref('tbScale', 'week') === 'day' ? 'day' : 'week'),
    zoom: clamp(Number(loadPref('tbZoom', 100)) || 100, 50, 200),
    treeWidth: clamp(Number(loadPref('tbTreeW', 340)) || 340, 240, 520),
    sideWidth: clamp(Number(loadPref('tbSideW', 520)) || 520, 420, 760),
    scrolledOnce: false,
    winStartMs: 0,
    winDays: 28,
    pxPerDay: 42,
    rangeDirty: true,
    pinnedRange: null,
    view: 'schedule',
    metricsData: null,
    artifactsData: null,
    artifactsDays: 14,
    artifactsKind: 'all',
  };

  const VIEWS = ['schedule', 'metrics', 'artifacts'];

  function clamp(n, lo, hi) { return Math.max(lo, Math.min(hi, n)); }
  function loadPref(k, fb) { try { const v = localStorage.getItem(k); return v === null ? fb : v; } catch { return fb; } }
  function savePref(k, v) { try { localStorage.setItem(k, String(v)); } catch {} }

  function showError(msg) {
    const box = $('tb-error');
    if (!box) return;
    box.textContent = msg || '';
    box.hidden = !msg;
  }

  async function apiGet(url) {
    const res = await fetch(url, { credentials: 'same-origin' });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
    return data;
  }

  async function apiPost(url, body) {
    const res = await fetch(url, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {}),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
    return data;
  }

  function safeHref(url) {
    try {
      const parsed = new URL(url);
      if (parsed.protocol === 'http:' || parsed.protocol === 'https:') return parsed.href;
    } catch {}
    return '';
  }

  function formatTime(iso) {
    if (!iso) return '';
    try {
      const d = new Date(iso);
      if (Number.isNaN(d.getTime())) return iso;
      return d.toLocaleString();
    } catch {
      return iso;
    }
  }

  function projectName(pid) {
    if (!pid) return '';
    const p = state.projects.find(item => item.id === pid);
    return p ? p.name : '';
  }

  function applyWidths() {
    const treeW = isPhone() ? 148 : state.treeWidth;
    document.documentElement.style.setProperty('--tb-tree-w', `${treeW}px`);
    document.documentElement.style.setProperty('--tb-side-w', `${state.sideWidth}px`);
    updateSideOverlay();
  }

  function updateSideOverlay() {
    const side = $('tb-side');
    if (!side) return;
    if (!state.sideOpen) {
      side.hidden = true;
      side.classList.remove('is-overlay');
      return;
    }
    side.hidden = false;
    if (isPhone()) {
      side.classList.add('is-overlay');
      return;
    }
    const free = window.innerWidth - state.treeWidth - state.sideWidth;
    side.classList.toggle('is-overlay', free < 320);
  }

  function initTheme() {
    const pick = $('tb-theme-select');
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

  function populateProjectSelects() {
    const filter = $('tb-project-filter');
    const prev = filter.value;
    filter.textContent = '';
    filter.appendChild(new Option('All projects', ''));
    for (const p of state.projects) filter.appendChild(new Option(p.name, p.id));
    filter.value = state.projects.some(p => p.id === prev) ? prev : '';

    const taskDlg = $('tb-task-dialog');
    const tfProj = $('tf-project');
    const tfParent = $('tf-parent');
    if (!taskDlg || !taskDlg.open) {
      tfProj.textContent = '';
      tfProj.appendChild(new Option('(No project)', ''));
      for (const p of state.projects) tfProj.appendChild(new Option(p.name, p.id));
      tfProj.value = state.projectFilter && state.projects.some(p => p.id === state.projectFilter) ? state.projectFilter : '';

      tfParent.textContent = '';
      tfParent.appendChild(new Option('(Top-level task)', ''));
      for (const t of state.tasks) {
        if (!t.parent_id) tfParent.appendChild(new Option(t.title, t.id));
      }
      tfParent.value = '';
    }
  }

  function renderSummary() {
    const box = $('tb-summary');
    box.textContent = '';
    const counts = {};
    for (const t of state.tasks) counts[t.computed_state] = (counts[t.computed_state] || 0) + 1;
    const order = [
      ['needs_you', 'Needs you'], ['working', 'Working'], ['waiting', 'Waiting'],
      ['paused', 'Paused'], ['unknown', 'Unknown'], ['idle', 'Idle'], ['resting', 'Resting'], ['done', 'Done'],
    ];
    for (const [key, label] of order) {
      if (counts[key]) box.appendChild(el('span', 'tb-summary-chip', `${label}: ${counts[key]}`));
    }
    if (!state.tasks.length) box.appendChild(el('span', 'tb-summary-chip', 'No tasks yet'));

    const pinBox = $('tb-needs-pin');
    const needs = state.tasks.filter(t => t.computed_state === 'needs_you');
    pinBox.textContent = '';
    if (!needs.length) {
      pinBox.hidden = true;
      return;
    }
    pinBox.hidden = false;
    for (const t of needs.slice(0, 3)) {
      const b = el('button', 'tb-pin-btn', `Needs you: ${t.title}`);
      b.type = 'button';
      b.onclick = () => selectTask(t.id);
      pinBox.appendChild(b);
    }
    if (needs.length > 3) {
      pinBox.appendChild(el('span', 'tb-summary-chip', `${needs.length - 3} more`));
    }
  }

  function orderTasksWithChildren(tasks) {
    const byId = new Map(tasks.map(t => [t.id, t]));
    const children = new Map();
    const roots = [];
    for (const t of tasks) {
      if (t.parent_id && byId.has(t.parent_id)) {
        if (!children.has(t.parent_id)) children.set(t.parent_id, []);
        children.get(t.parent_id).push(t);
      } else {
        roots.push(t);
      }
    }
    const ordered = [];
    for (const root of roots) {
      const kids = children.get(root.id) || [];
      ordered.push({ task: root, isChild: false, children: kids });
      for (const ch of kids) ordered.push({ task: ch, isChild: true, children: [] });
    }
    return ordered;
  }

  function computeRange(items) {
    const today = startOfDay(new Date());
    let minMs = today.getTime() - 14 * DAY_MS;
    let maxMs = today.getTime() + 28 * DAY_MS;
    for (const { task } of items) {
      const c = Date.parse(task.created_at || '');
      if (Number.isFinite(c)) minMs = Math.min(minMs, startOfDay(new Date(c)).getTime() - 2 * DAY_MS);
      const due = parseDay(task.due_date);
      if (due) maxMs = Math.max(maxMs, due.getTime() + 4 * DAY_MS);
      const done = Date.parse(task.done_at || '');
      if (Number.isFinite(done)) maxMs = Math.max(maxMs, startOfDay(new Date(done)).getTime() + 3 * DAY_MS);
    }
    const basePx = state.scale === 'day' ? 96 : 36;
    const pxPerDay = Math.round(basePx * (state.zoom / 100));
    const days = Math.max(21, Math.ceil((maxMs - minMs) / DAY_MS));
    state.winStartMs = minMs;
    state.winDays = days;
    state.pxPerDay = Math.max(18, pxPerDay);
    return { startMs: minMs, days, pxPerDay: state.pxPerDay, width: days * state.pxPerDay };
  }

  function xOfMs(ms) {
    return ((ms - state.winStartMs) / DAY_MS) * state.pxPerDay;
  }

  function renderSchedule() {
    const scrollEl = $('tb-schedule-scroll');
    const prevScrollTop = scrollEl.scrollTop;
    const prevAnchorMs = state.scrolledOnce
      ? state.winStartMs + (scrollEl.scrollLeft / state.pxPerDay) * DAY_MS
      : null;

    renderSummary();
    const items = orderTasksWithChildren(state.tasks);
    const range = computeRange(items);

    const headTime = $('tb-thead-time');
    headTime.style.width = `${range.width}px`;
    headTime.textContent = '';

    const todayMs = startOfDay(new Date()).getTime();
    const nowMs = Date.now();
    const step = state.scale === 'day' ? 1 : 7;
    for (let i = 0; i <= range.days; i += step) {
      const ms = range.startMs + i * DAY_MS;
      const tick = el('div', 'tb-tick' + (Math.abs(ms - todayMs) < DAY_MS / 2 ? ' is-today' : ''), fmtDate(new Date(ms)));
      tick.style.left = `${xOfMs(ms)}px`;
      headTime.appendChild(tick);
    }

    const rowsEl = $('tb-rows');
    rowsEl.textContent = '';
    if (!items.length) {
      const emptyRow = el('div', 'tb-empty', 'Create a task with "+ Task" to get started.');
      rowsEl.appendChild(emptyRow);
      $('tb-arrows').textContent = '';
      return;
    }

    const rowIndex = new Map();
    const barEndById = new Map();
    const barStartById = new Map();
    items.forEach(({ task }, idx) => rowIndex.set(task.id, idx));

    items.forEach(({ task, isChild, children }) => {
      const row = el('div', 'tb-srow' + (task.id === state.selectedId ? ' is-selected' : ''));
      row.dataset.taskId = task.id;

      const tree = el('div', 'tb-stree' + (isChild ? ' is-child' : ''));
      tree.onclick = () => selectTask(task.id);
      const main = el('div', 'tb-stree-main');
      main.appendChild(el('div', 'tb-stree-title', task.title));
      const parts = [];
      const pName = projectName(task.project_id);
      if (pName) parts.push(pName);
      if (children.length) {
        const doneCount = children.filter(c => c.computed_state === 'done').length;
        parts.push(`${doneCount}/${children.length}`);
      }
      if (task.created_at) parts.push(`Created ${fmtDate(task.created_at)}`);
      if (task.waiting_on) parts.push(`Waiting: ${task.waiting_on}`);
      main.appendChild(el('div', 'tb-stree-sub', parts.join(' · ')));
      tree.append(main, el('span', `tb-badge state-${task.computed_state}`, task.state_label || task.computed_state));

      const timeCell = el('div', 'tb-stime');
      timeCell.style.width = `${range.width}px`;
      timeCell.onclick = () => selectTask(task.id);

      const nowLine = el('div', 'tb-now-line');
      nowLine.style.left = `${xOfMs(nowMs)}px`;
      timeCell.appendChild(nowLine);

      const createdMs = Date.parse(task.created_at || '');
      const dueDateObj = parseDay(task.due_date);
      const dueMs = dueDateObj ? dueDateObj.getTime() + DAY_MS * 0.5 : null;
      const doneMs = Date.parse(task.done_at || '');
      const st = task.computed_state;

      if (children.length) {
        let minC = Infinity, maxC = -Infinity;
        for (const ch of children) {
          const cs = Date.parse(ch.created_at || '');
          const ce = ch.computed_state === 'done' && Number.isFinite(Date.parse(ch.done_at || '')) ? Date.parse(ch.done_at) : nowMs;
          if (Number.isFinite(cs)) minC = Math.min(minC, cs);
          if (Number.isFinite(ce)) maxC = Math.max(maxC, ce);
        }
        if (minC < maxC && Number.isFinite(minC)) {
          const pBar = el('div', 'tb-bar-parent');
          pBar.style.left = `${xOfMs(minC)}px`;
          pBar.style.width = `${Math.max(8, xOfMs(maxC) - xOfMs(minC))}px`;
          timeCell.appendChild(pBar);
        }
      } else if (st === 'done' && Number.isFinite(createdMs)) {
        const endMs = Number.isFinite(doneMs) && doneMs >= createdMs ? doneMs : Math.max(createdMs + 3600000, nowMs);
        const bar = el('div', 'tb-bar state-done' + (task.done_estimated ? ' is-est' : ''), task.done_estimated ? 'about' : '');
        const x1 = xOfMs(createdMs);
        const x2 = xOfMs(endMs);
        bar.style.left = `${x1}px`;
        bar.style.width = `${Math.max(8, x2 - x1)}px`;
        barStartById.set(task.id, x1);
        barEndById.set(task.id, x2);
        timeCell.appendChild(bar);
      } else if (['working', 'needs_you', 'paused', 'unknown'].includes(st) && Number.isFinite(createdMs)) {
        const x1 = xOfMs(createdMs);
        const x2 = Math.max(x1 + 10, xOfMs(nowMs));
        const bar = el('div', `tb-bar state-${st}`);
        bar.style.left = `${x1}px`;
        bar.style.width = `${x2 - x1}px`;
        barStartById.set(task.id, x1);
        barEndById.set(task.id, x2);
        timeCell.appendChild(bar);
      } else if (st === 'waiting' && Number.isFinite(createdMs)) {
        const x1 = xOfMs(createdMs);
        const xNow = Math.max(x1 + 10, xOfMs(nowMs));
        const bar = el('div', 'tb-bar state-waiting');
        bar.style.left = `${x1}px`;
        bar.style.width = `${xNow - x1}px`;
        barStartById.set(task.id, x1);
        barEndById.set(task.id, xNow);
        timeCell.appendChild(bar);
        if (dueMs && dueMs > nowMs) {
          const ext = el('div', 'tb-bar-dash');
          ext.style.left = `${xNow}px`;
          ext.style.width = `${Math.max(8, xOfMs(dueMs) - xNow)}px`;
          timeCell.appendChild(ext);
        }
      } else if (st === 'idle' || st === 'resting') {
        if (dueMs) {
          const box = el('div', 'tb-bar-dash');
          const dx = xOfMs(dueMs);
          box.style.left = `${dx - 10}px`;
          box.style.width = '20px';
          barStartById.set(task.id, dx - 10);
          barEndById.set(task.id, dx + 10);
          timeCell.appendChild(box);
        } else {
          const nd = el('span', 'tb-nodate', 'No date');
          nd.style.left = `${xOfMs(nowMs) + 8}px`;
          timeCell.appendChild(nd);
        }
      }

      if (dueDateObj) {
        const dx = xOfMs(dueMs);
        const overdue = st !== 'done' && dueDateObj.getTime() < todayMs;
        const dm = el('div', 'tb-due-diamond' + (overdue ? ' is-late' : ''));
        dm.style.left = `${dx}px`;
        dm.title = `Due ${fmtDate(task.due_date, true)}`;
        timeCell.appendChild(dm);
        if (overdue) {
          const lb = el('span', 'tb-due-label', 'Overdue');
          lb.style.left = `${dx + 12}px`;
          timeCell.appendChild(lb);
        }
      }

      row.append(tree, timeCell);
      rowsEl.appendChild(row);
    });

    const svg = $('tb-arrows');
    const treeW = isPhone() ? 148 : state.treeWidth;
    svg.setAttribute('width', String(treeW + range.width));
    svg.setAttribute('height', String(items.length * ROW_H));
    svg.textContent = '';
    const ns = 'http://www.w3.org/2000/svg';
    items.forEach(({ task }) => {
      if (!Array.isArray(task.after)) return;
      const toIdx = rowIndex.get(task.id);
      const toX = barStartById.get(task.id);
      if (toIdx === undefined || toX === undefined) return;
      for (const depId of task.after) {
        const fromIdx = rowIndex.get(depId);
        const fromX = barEndById.get(depId);
        if (fromIdx === undefined || fromX === undefined) continue;
        // Never draw backwards-pointing arrows or arrows contradicted by timestamps.
        if (fromX > toX) continue;
        const y1 = fromIdx * ROW_H + ROW_H / 2;
        const y2 = toIdx * ROW_H + ROW_H / 2;
        const path = document.createElementNS(ns, 'path');
        const midX = (fromX + toX) / 2;
        path.setAttribute('d', `M ${treeW + fromX} ${y1} C ${treeW + midX} ${y1}, ${treeW + midX} ${y2}, ${treeW + toX} ${y2}`);
        path.setAttribute('fill', 'none');
        path.setAttribute('stroke', 'var(--live-line, #6b7280)');
        path.setAttribute('stroke-width', '1.5');
        svg.appendChild(path);
      }
    });

    if (prevAnchorMs !== null) {
      scrollEl.scrollLeft = Math.max(0, xOfMs(prevAnchorMs));
      scrollEl.scrollTop = prevScrollTop;
    } else if (!state.scrolledOnce) {
      state.scrolledOnce = true;
      const visibleTimeW = Math.max(200, scrollEl.clientWidth - treeW);
      scrollEl.scrollLeft = Math.max(0, xOfMs(todayMs) - visibleTimeW / 3);
    }
  }

  function jumpToday() {
    const scrollEl = $('tb-schedule-scroll');
    const treeW = isPhone() ? 148 : state.treeWidth;
    const todayMs = startOfDay(new Date()).getTime();
    const visibleTimeW = Math.max(200, scrollEl.clientWidth - treeW);
    scrollEl.scrollLeft = Math.max(0, xOfMs(todayMs) - visibleTimeW / 3);
  }

  function setSideTab(tab) {
    state.sideTab = tab === 'room' ? 'room' : 'details';
    $('tb-tab-details').setAttribute('aria-selected', String(state.sideTab === 'details'));
    $('tb-tab-room').setAttribute('aria-selected', String(state.sideTab === 'room'));
    $('tb-pane-details').hidden = state.sideTab !== 'details';
    $('tb-pane-room').hidden = state.sideTab !== 'room';
    if (state.sideTab === 'room') syncRoomFrame();
  }

  function syncRoomFrame() {
    const chips = $('tb-room-chips');
    const empty = $('tb-room-empty');
    const host = $('tb-room-host');
    const liveRooms = Array.isArray(state.selectedTask?.live_rooms) ? state.selectedTask.live_rooms : [];
    chips.textContent = '';
    if (!liveRooms.length) {
      empty.hidden = false;
      host.textContent = '';
      state.activeRoomKey = '';
      return;
    }
    empty.hidden = true;
    const currentKey = liveRooms.some(r => `${r.name}:${r.ref || ''}` === state.activeRoomKey)
      ? state.activeRoomKey
      : `${liveRooms[0].name}:${liveRooms[0].ref || ''}`;
    state.activeRoomKey = currentKey;
    for (const lr of liveRooms) {
      const key = `${lr.name}:${lr.ref || ''}`;
      const b = el('button', 'tb-room-chip' + (key === currentKey ? ' is-active' : ''), lr.name);
      b.type = 'button';
      b.onclick = () => {
        state.activeRoomKey = key;
        syncRoomFrame();
      };
      chips.appendChild(b);
    }
    const active = liveRooms.find(r => `${r.name}:${r.ref || ''}` === currentKey) || liveRooms[0];
    const refQ = active.ref ? `&ref=${encodeURIComponent(active.ref)}` : '';
    const wantSrc = `./?embed=room&room=${encodeURIComponent(active.name)}${refQ}`;
    const existing = host.querySelector('iframe');
    if (existing && existing.dataset.roomKey === currentKey) return;
    host.textContent = '';
    const frame = document.createElement('iframe');
    frame.className = 'tb-room-frame';
    frame.dataset.roomKey = currentKey;
    frame.src = wantSrc;
    frame.title = `Room ${active.name}`;
    host.appendChild(frame);
  }

  function closeSide() {
    state.sideOpen = false;
    $('tb-room-host').textContent = '';
    state.activeRoomKey = '';
    updateSideOverlay();
  }

  async function selectTask(taskId) {
    state.selectedId = taskId;
    state.sideOpen = true;
    updateSideOverlay();
    renderSchedule();
    try {
      const data = await apiGet(`api/board/task?id=${encodeURIComponent(taskId)}`);
      state.selectedTask = data.task;
      renderDetail();
      if (state.sideTab === 'room') syncRoomFrame();
    } catch (err) {
      showError(err.message);
    }
  }

  async function startRoomForTask(task) {
    const reqText = [
      task.title,
      task.body || '',
      task.done_criteria ? `Done criteria: ${task.done_criteria}` : '',
    ].filter(Boolean).join('\n\n');
    try {
      const opened = await apiPost('api/open', {
        client: 'codex',
        dir: task.work_dir || '',
        name: task.title.slice(0, 50),
      });
      if (!opened.room) throw new Error('Room was not opened');
      await apiPost('api/board/tasks/update', {
        id: task.id,
        expected_version: task.version,
        room_name: opened.room,
      });
      try { sessionStorage.setItem('roomdeck-draft:' + opened.room, reqText); } catch {}
      const refQuery = opened.ref ? `&ref=${encodeURIComponent(opened.ref)}` : '';
      location.assign(`./?from=board&room=${encodeURIComponent(opened.room)}${refQuery}`);
    } catch (err) {
      showError(err.message);
    }
  }

  function renderDetail() {
    const empty = $('tb-detail-empty');
    const body = $('tb-detail-body');
    const task = state.selectedTask;
    if (!task) {
      empty.hidden = false;
      body.hidden = true;
      body.textContent = '';
      return;
    }
    empty.hidden = true;
    body.hidden = false;
    body.textContent = '';

    const head = el('div', 'tb-detail-head');
    head.appendChild(el('h2', '', task.title));
    head.appendChild(el('span', `tb-badge state-${task.computed_state}`, task.state_label || task.computed_state));
    body.appendChild(head);

    const meta = [];
    if (task.created_at) meta.push(`Created ${fmtDate(task.created_at)}`);
    if (task.due_date) meta.push(`Due ${fmtDate(task.due_date, true)}`);
    if (task.done_at) meta.push(`Done ${task.done_estimated ? 'about ' : ''}${fmtDate(task.done_at)}`);
    if (Array.isArray(task.state_reasons) && task.state_reasons.length) meta.push(...task.state_reasons);
    if (meta.length) body.appendChild(el('div', 'tb-row-meta', meta.join(' · ')));

    const actions = el('div', 'tb-actions');
    const startBtn = el('button', 'tb-btn primary', 'Start a room');
    startBtn.type = 'button';
    startBtn.onclick = () => startRoomForTask(task);
    actions.appendChild(startBtn);

    const copyBtn = el('button', 'tb-btn', 'Copy request');
    copyBtn.type = 'button';
    copyBtn.onclick = async () => {
      const txt = [task.title, task.body || '', task.done_criteria ? `Done criteria: ${task.done_criteria}` : ''].filter(Boolean).join('\n\n');
      try {
        await navigator.clipboard.writeText(txt);
        copyBtn.textContent = 'Copied';
        setTimeout(() => { copyBtn.textContent = 'Copy request'; }, 1500);
      } catch { showError('Clipboard unavailable'); }
    };
    actions.appendChild(copyBtn);

    const liveRooms = Array.isArray(task.live_rooms) ? task.live_rooms : [];
    for (const lr of liveRooms) {
      if (!lr || !lr.name) continue;
      const openSide = el('button', 'tb-btn', `Open ${lr.name}`);
      openSide.type = 'button';
      openSide.onclick = () => {
        state.activeRoomKey = `${lr.name}:${lr.ref || ''}`;
        setSideTab('room');
      };
      actions.appendChild(openSide);
    }
    if (!liveRooms.length && task.room_name) {
      actions.appendChild(el('span', 'tb-summary-chip', `Room: ${task.room_name} (not running)`));
    }
    body.appendChild(actions);

    if (Array.isArray(task.asks) && task.asks.length) {
      const sec = el('div', 'tb-section');
      sec.appendChild(el('h3', '', 'Open questions (Remind)'));
      for (const a of task.asks) {
        const card = el('div', 'tb-ask-card');
        card.appendChild(el('div', '', a.text || a.question || 'Pending question'));
        const row = el('div', 'tb-actions');
        const yesBtn = el('button', 'tb-btn primary', 'Yes');
        yesBtn.type = 'button';
        yesBtn.onclick = async () => {
          try { await apiPost('api/asks/decide', { id: a.id, decision: 'yes' }); await refresh(); await selectTask(task.id); }
          catch (err) { showError(err.message); }
        };
        const noBtn = el('button', 'tb-btn', 'No');
        noBtn.type = 'button';
        noBtn.onclick = async () => {
          try { await apiPost('api/asks/decide', { id: a.id, decision: 'no' }); await refresh(); await selectTask(task.id); }
          catch (err) { showError(err.message); }
        };
        row.append(yesBtn, noBtn);
        card.appendChild(row);
        sec.appendChild(card);
      }
      body.appendChild(sec);
    }

    const editForm = document.createElement('form');
    const makeField = (label, inputEl) => {
      const wrap = el('div', 'tb-field');
      wrap.append(el('label', '', label), inputEl);
      return wrap;
    };

    const statusSel = document.createElement('select');
    for (const st of ['open', 'waiting', 'paused', 'resting', 'done']) statusSel.appendChild(new Option(st, st));
    statusSel.value = task.status || 'open';

    const dueInput = document.createElement('input');
    dueInput.type = 'date';
    dueInput.value = task.due_date || '';

    const waitInput = document.createElement('input');
    waitInput.value = task.waiting_on || '';
    waitInput.placeholder = 'Person, room, or dependency';

    const roomInput = document.createElement('input');
    roomInput.value = task.room_name || '';
    roomInput.placeholder = 'room-1';

    const dirInput = document.createElement('input');
    dirInput.value = task.work_dir || '';
    dirInput.placeholder = '/path/to/repo';

    const critInput = document.createElement('input');
    critInput.value = task.done_criteria || '';
    critInput.placeholder = 'Observable pass condition';

    const remArea = document.createElement('textarea');
    remArea.rows = 2;
    remArea.value = Array.isArray(task.remaining) ? task.remaining.join('\n') : '';
    remArea.placeholder = 'One remaining item per line';

    const linkInput = document.createElement('input');
    linkInput.value = task.link_url || '';
    linkInput.placeholder = 'https://...';

    const bodyArea = document.createElement('textarea');
    bodyArea.rows = 3;
    bodyArea.value = task.body || '';

    editForm.append(
      makeField('Status', statusSel),
      makeField('Due date', dueInput),
      makeField('Waiting on', waitInput),
      makeField('Linked room', roomInput),
      makeField('Working directory', dirInput),
      makeField('Done criteria', critInput),
      makeField('Remaining items (blocks done)', remArea),
      makeField('Link (http/https)', linkInput),
      makeField('Notes / request', bodyArea),
    );

    if (task.link_url) {
      const href = safeHref(task.link_url);
      if (href) {
        const a = el('a', 'tb-link', href);
        a.href = href;
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
        editForm.appendChild(a);
      }
    }

    const saveRow = el('div', 'tb-actions');
    const saveBtn = el('button', 'tb-btn primary', 'Save changes');
    saveBtn.type = 'submit';
    saveRow.appendChild(saveBtn);
    editForm.appendChild(saveRow);

    editForm.onsubmit = async ev => {
      ev.preventDefault();
      showError('');
      try {
        await apiPost('api/board/tasks/update', {
          id: task.id,
          expected_version: task.version,
          status: statusSel.value,
          due_date: dueInput.value,
          waiting_on: waitInput.value,
          room_name: roomInput.value,
          work_dir: dirInput.value,
          done_criteria: critInput.value,
          remaining: remArea.value.split('\n').map(s => s.trim()).filter(Boolean),
          link_url: linkInput.value,
          body: bodyArea.value,
        });
        await refresh();
        await selectTask(task.id);
      } catch (err) {
        showError(err.message);
      }
    };
    body.appendChild(editForm);

    const noteSec = el('div', 'tb-section');
    noteSec.appendChild(el('h3', '', 'Notes'));
    for (const n of task.notes || []) {
      const card = el('div', 'tb-note');
      card.appendChild(el('div', '', n.body));
      card.appendChild(el('div', 'tb-note-meta', formatTime(n.created_at)));
      noteSec.appendChild(card);
    }
    const noteForm = document.createElement('form');
    const noteInput = document.createElement('textarea');
    noteInput.rows = 2;
    noteInput.placeholder = 'Add a note...';
    const noteBtn = el('button', 'tb-btn', 'Add note');
    noteBtn.type = 'submit';
    noteForm.append(noteInput, el('div', 'tb-actions'));
    noteForm.lastChild.appendChild(noteBtn);
    noteForm.onsubmit = async ev => {
      ev.preventDefault();
      if (!noteInput.value.trim()) return;
      try {
        await apiPost('api/board/tasks/note', { id: task.id, body: noteInput.value.trim() });
        noteInput.value = '';
        await selectTask(task.id);
      } catch (err) {
        showError(err.message);
      }
    };
    noteSec.appendChild(noteForm);
    body.appendChild(noteSec);
  }

  function syncScaleControls() {
    $('tb-scale-day').setAttribute('aria-pressed', String(state.scale === 'day'));
    $('tb-scale-week').setAttribute('aria-pressed', String(state.scale === 'week'));
    $('tb-zoom-val').textContent = `${state.zoom}%`;
  }

  function bindResizers() {
    const startDrag = (handle, onMove) => {
      if (!handle) return;
      handle.addEventListener('pointerdown', ev => {
        ev.preventDefault();
        const startX = ev.clientX;
        const move = e => onMove(e.clientX - startX);
        const up = () => {
          document.removeEventListener('pointermove', move);
          document.removeEventListener('pointerup', up);
        };
        document.addEventListener('pointermove', move);
        document.addEventListener('pointerup', up);
      });
    };
    let treeBase = state.treeWidth;
    const tr = $('tb-tree-resizer');
    if (tr) tr.addEventListener('pointerdown', () => { treeBase = state.treeWidth; });
    startDrag(tr, dx => {
      state.treeWidth = clamp(treeBase + dx, 240, 520);
      savePref('tbTreeW', state.treeWidth);
      applyWidths();
      renderSchedule();
    });
    let sideBase = state.sideWidth;
    const sr = $('tb-side-resizer');
    if (sr) sr.addEventListener('pointerdown', () => { sideBase = state.sideWidth; });
    startDrag(sr, dx => {
      state.sideWidth = clamp(sideBase - dx, 420, 760);
      savePref('tbSideW', state.sideWidth);
      applyWidths();
    });
  }

  function renderMetricsView() {
    const root = $('tb-view-metrics');
    if (!root) return;
    root.textContent = '';
    const data = state.metricsData;
    if (!data) {
      root.appendChild(el('div', 'tb-empty', 'Loading metrics...'));
      return;
    }

    const head = el('div', 'tb-panel-head');
    head.appendChild(el('h2', '', 'Metrics'));
    head.appendChild(el('span', 'tb-muted-sm', `As of ${fmtDate(data.as_of, true)} · Last ${data.window_days} days`));
    root.appendChild(head);

    const kpis = el('div', 'tb-kpi-grid');
    const k = data.kpis || {};
    const kpiItems = [
      ['Open', k.open ?? 0, ''],
      ['Needs you', k.needs_you ?? 0, (k.needs_you || 0) > 0 ? 'is-needs' : ''],
      ['Working', k.working ?? 0, (k.working || 0) > 0 ? 'is-working' : ''],
      ['Overdue', k.overdue ?? 0, (k.overdue || 0) > 0 ? 'is-late' : ''],
      ['Done (7d)', k.done_7d ?? 0, ''],
      ['Done (14d)', k.done_14d ?? 0, ''],
    ];
    for (const [label, value, mod] of kpiItems) {
      const card = el('div', 'tb-kpi-card' + (mod ? ` ${mod}` : ''));
      card.appendChild(el('div', 'tb-kpi-val', String(value)));
      card.appendChild(el('div', 'tb-kpi-lbl', label));
      kpis.appendChild(card);
    }
    root.appendChild(kpis);

    const tpSec = el('div', 'tb-sec');
    tpSec.appendChild(el('h3', '', 'Daily completions (14 days)'));
    const bars = el('div', 'tb-bars');
    const tp = Array.isArray(data.throughput) ? data.throughput : [];
    const maxDone = Math.max(1, ...tp.map(d => Number(d.done) || 0));
    for (const item of tp) {
      const col = el('div', 'tb-bar-col');
      const count = Number(item.done) || 0;
      const pct = Math.round((count / maxDone) * 100);
      const bar = el('div', 'tb-bar-fill' + (item.estimated ? ' is-est' : ''));
      bar.style.height = `${count > 0 ? Math.max(12, pct) : 2}%`;
      bar.title = `${fmtDate(item.day, true)}: ${count} done${item.estimated ? ` (${item.estimated} estimated)` : ''}`;
      col.appendChild(bar);
      col.appendChild(el('span', 'tb-bar-lbl', String(item.day || '').slice(8, 10)));
      bars.appendChild(col);
    }
    tpSec.appendChild(bars);
    root.appendChild(tpSec);

    const stSec = el('div', 'tb-sec');
    stSec.appendChild(el('h3', '', 'Tasks by state'));
    const stWrap = el('div', 'tb-state-chips');
    for (const row of data.states || []) {
      const chip = el('span', `tb-state-chip st-${row.state}`);
      chip.textContent = `${String(row.state).replace('_', ' ')}: ${row.count}`;
      stWrap.appendChild(chip);
    }
    stSec.appendChild(stWrap);
    root.appendChild(stSec);

    const pjSec = el('div', 'tb-sec');
    pjSec.appendChild(el('h3', '', 'Projects'));
    const rows = Array.isArray(data.projects) ? data.projects : [];
    if (!rows.length) {
      pjSec.appendChild(el('div', 'tb-empty', 'No projects yet.'));
    } else {
      const tableWrap = el('div', 'tb-table-wrap');
      const table = el('table', 'tb-data-table');
      const thead = el('thead');
      const htr = el('tr');
      htr.appendChild(el('th', '', 'Project'));
      for (const h of ['Open', 'Working', 'Needs you', 'Overdue', 'Done (14d)']) {
        htr.appendChild(el('th', 'num', h));
      }
      thead.appendChild(htr);
      table.appendChild(thead);
      const tbody = el('tbody');
      for (const r of rows) {
        const tr = el('tr');
        tr.appendChild(el('td', '', r.name));
        tr.appendChild(el('td', 'num', String(r.open)));
        tr.appendChild(el('td', 'num', String(r.working)));
        tr.appendChild(el('td', 'num', String(r.needs_you)));
        tr.appendChild(el('td', r.overdue > 0 ? 'num is-late' : 'num', String(r.overdue)));
        tr.appendChild(el('td', 'num', String(r.done_14d)));
        tbody.appendChild(tr);
      }
      table.appendChild(tbody);
      tableWrap.appendChild(table);
      pjSec.appendChild(tableWrap);
    }
    root.appendChild(pjSec);

    const unavail = Array.isArray(data.unavailable) ? data.unavailable : [];
    if (unavail.length) {
      const uSec = el('div', 'tb-sec');
      uSec.appendChild(el('h3', '', 'Not connected in standalone edition'));
      const list = el('ul', 'tb-unavail-list');
      for (const u of unavail) {
        list.appendChild(el('li', '', `${u.label}: ${u.reason}`));
      }
      uSec.appendChild(list);
      root.appendChild(uSec);
    }
  }

  function renderArtifactsView() {
    const root = $('tb-view-artifacts');
    if (!root) return;
    root.textContent = '';
    const data = state.artifactsData;
    if (!data) {
      root.appendChild(el('div', 'tb-empty', 'Loading artifacts...'));
      return;
    }

    const head = el('div', 'tb-panel-head');
    head.appendChild(el('h2', '', 'Artifacts'));
    const controls = el('div', 'tb-art-controls');
    for (const d of [14, 30]) {
      const b = el('button', 'tb-btn tb-btn-sm' + (state.artifactsDays === d ? ' primary' : ''), `${d}d`);
      b.type = 'button';
      b.onclick = () => {
        state.artifactsDays = d;
        loadArtifacts();
      };
      controls.appendChild(b);
    }
    head.appendChild(controls);
    root.appendChild(head);

    const chips = el('div', 'tb-art-chips');
    const counts = data.counts || {};
    const kinds = [
      ['all', `All (${data.count || 0})`],
      ['pr', `PR / Issue (${counts.pr || 0})`],
      ['doc', `Docs (${counts.doc || 0})`],
      ['video', `Video (${counts.video || 0})`],
      ['image', `Images (${counts.image || 0})`],
      ['url', `Links (${counts.url || 0})`],
    ];
    for (const [k, label] of kinds) {
      const b = el('button', 'tb-chip' + (state.artifactsKind === k ? ' is-active' : ''), label);
      b.type = 'button';
      b.onclick = () => {
        state.artifactsKind = k;
        renderArtifactsView();
      };
      chips.appendChild(b);
    }
    root.appendChild(chips);

    const items = (data.items || []).filter(item => state.artifactsKind === 'all' || item.kind === state.artifactsKind);
    if (!items.length) {
      root.appendChild(el('div', 'tb-empty', 'No http/https links attached to tasks in this window.'));
    } else {
      const list = el('div', 'tb-art-list');
      for (const item of items) {
        const href = safeHref(item.url);
        if (!href) continue;
        const row = el('div', 'tb-art-row');
        const main = el('div', 'tb-art-main');
        const a = el('a', 'tb-link tb-art-url', item.url);
        a.href = href;
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
        main.appendChild(a);
        main.appendChild(el('div', 'tb-art-meta', `${item.project_name} · ${item.task_title} · ${fmtDate(item.updated_at)}`));
        row.appendChild(el('span', 'tb-art-kind', item.kind));
        row.appendChild(main);
        const openTask = el('button', 'tb-btn tb-btn-sm', 'Task');
        openTask.type = 'button';
        openTask.onclick = () => {
          showView('schedule');
          selectTask(item.task_id);
        };
        row.appendChild(openTask);
        list.appendChild(row);
      }
      root.appendChild(list);
    }

    if (data.local_files && !data.local_files.available) {
      root.appendChild(el('div', 'tb-note-muted', data.local_files.reason));
    }
  }

  async function loadMetrics() {
    try {
      const params = new URLSearchParams();
      if (state.projectFilter) params.set('project_id', state.projectFilter);
      state.metricsData = await apiGet(`api/board/metrics?${params.toString()}`);
      if (state.view === 'metrics') renderMetricsView();
    } catch (err) {
      showError(err.message);
    }
  }

  async function loadArtifacts() {
    try {
      const params = new URLSearchParams();
      params.set('days', String(state.artifactsDays));
      if (state.projectFilter) params.set('project_id', state.projectFilter);
      state.artifactsData = await apiGet(`api/board/artifacts?${params.toString()}`);
      if (state.view === 'artifacts') renderArtifactsView();
    } catch (err) {
      showError(err.message);
    }
  }

  function showView(nextView, { pushUrl = true } = {}) {
    const view = VIEWS.includes(nextView) ? nextView : 'schedule';
    state.view = view;
    for (const v of VIEWS) {
      const btn = $(`tb-view-btn-${v}`);
      if (btn) btn.setAttribute('aria-selected', v === view ? 'true' : 'false');
      const sec = $(`tb-view-${v}`);
      if (sec) sec.hidden = v !== view;
    }
    const schedOnly = [
      $('tb-scale-day')?.parentElement,
      $('tb-zoom-out')?.parentElement,
      $('tb-today-btn'),
      $('tb-show-done')?.parentElement,
    ];
    for (const node of schedOnly) {
      if (node) node.hidden = view !== 'schedule';
    }
    if (view !== 'schedule') {
      const side = $('tb-side');
      if (side) side.hidden = true;
    } else {
      updateSideOverlay();
    }
    if (pushUrl) {
      const url = new URL(location.href);
      if (view === 'schedule') url.searchParams.delete('view');
      else url.searchParams.set('view', view);
      history.replaceState(null, '', url.toString());
    }
    if (view === 'metrics') {
      renderMetricsView();
      loadMetrics();
    } else if (view === 'artifacts') {
      renderArtifactsView();
      loadArtifacts();
    }
  }

  async function refresh() {
    try {
      const params = new URLSearchParams();
      if (state.projectFilter) params.set('project_id', state.projectFilter);
      params.set('include_done', state.showDone ? '1' : '0');
      const data = await apiGet(`api/board/state?${params.toString()}`);
      state.projects = data.projects || [];
      state.tasks = data.tasks || [];
      state.rooms = data.rooms || [];
      populateProjectSelects();
      if (state.view === 'schedule') renderSchedule();
      else if (state.view === 'metrics') loadMetrics();
      else if (state.view === 'artifacts') loadArtifacts();
      showError('');
    } catch (err) {
      showError(err.message);
    }
  }

  for (const v of VIEWS) {
    const btn = $(`tb-view-btn-${v}`);
    if (btn) btn.onclick = () => showView(v);
  }

  $('tb-project-filter').onchange = e => { state.projectFilter = e.target.value; refresh(); };
  $('tb-show-done').onchange = e => { state.showDone = e.target.checked; refresh(); };
  $('tb-scale-day').onclick = () => { state.scale = 'day'; savePref('tbScale', 'day'); syncScaleControls(); renderSchedule(); };
  $('tb-scale-week').onclick = () => { state.scale = 'week'; savePref('tbScale', 'week'); syncScaleControls(); renderSchedule(); };
  $('tb-zoom-out').onclick = () => { state.zoom = clamp(state.zoom - 25, 50, 200); savePref('tbZoom', state.zoom); syncScaleControls(); renderSchedule(); };
  $('tb-zoom-in').onclick = () => { state.zoom = clamp(state.zoom + 25, 50, 200); savePref('tbZoom', state.zoom); syncScaleControls(); renderSchedule(); };
  $('tb-today-btn').onclick = jumpToday;
  $('tb-tab-details').onclick = () => setSideTab('details');
  $('tb-tab-room').onclick = () => setSideTab('room');
  $('tb-side-close').onclick = closeSide;

  $('tb-new-task-btn').onclick = () => { populateProjectSelects(); $('tb-task-dialog').showModal(); };
  $('tf-cancel').onclick = () => $('tb-task-dialog').close();
  $('tb-task-form').onsubmit = async ev => {
    ev.preventDefault();
    try {
      const res = await apiPost('api/board/tasks', {
        title: $('tf-title').value,
        project_id: $('tf-project').value,
        parent_id: $('tf-parent').value,
        due_date: $('tf-due').value,
        work_dir: $('tf-dir').value,
        link_url: $('tf-link').value,
        done_criteria: $('tf-criteria').value,
        body: $('tf-body').value,
      });
      $('tb-task-form').reset();
      $('tb-task-dialog').close();
      await refresh();
      if (res.task?.id) await selectTask(res.task.id);
    } catch (err) {
      showError(err.message);
    }
  };

  $('tb-new-project-btn').onclick = () => $('tb-project-dialog').showModal();
  $('pf-cancel').onclick = () => $('tb-project-dialog').close();
  $('tb-project-form').onsubmit = async ev => {
    ev.preventDefault();
    try {
      await apiPost('api/board/projects', {
        name: $('pf-name').value,
        work_dir: $('pf-dir').value,
        description: $('pf-desc').value,
      });
      $('tb-project-form').reset();
      $('tb-project-dialog').close();
      await refresh();
    } catch (err) {
      showError(err.message);
    }
  };

  let initialDeepLinkDone = false;
  async function applyInitialDeepLink() {
    if (initialDeepLinkDone) return;
    initialDeepLinkDone = true;
    const sp = new URLSearchParams(location.search);
    const wantView = sp.get('view') || '';
    const wantProject = sp.get('project') || '';
    const wantTask = sp.get('task') || '';
    if (wantView && VIEWS.includes(wantView)) {
      showView(wantView, { pushUrl: false });
    }
    if (wantProject && state.projects.some(p => p.id === wantProject)) {
      state.projectFilter = wantProject;
      $('tb-project-filter').value = wantProject;
      await refresh();
    }
    if (wantTask && state.tasks.some(t => t.id === wantTask)) {
      await selectTask(wantTask);
    } else if (wantTask && !state.showDone) {
      try {
        const res = await apiGet(`api/board/task?id=${encodeURIComponent(wantTask)}`);
        if (res.task) {
          state.selectedId = res.task.id;
          state.selectedTask = res.task;
          state.sideOpen = true;
          updateSideOverlay();
          renderSchedule();
          renderDetail();
        }
      } catch {}
    }
  }

  addEventListener('resize', applyWidths);
  initTheme();
  applyWidths();
  syncScaleControls();
  bindResizers();
  refresh().then(() => applyInitialDeepLink());
  setInterval(() => { if (!document.hidden) refresh(); }, 5000);
})();
