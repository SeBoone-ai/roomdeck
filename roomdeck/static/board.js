'use strict';

(() => {
  const $ = id => document.getElementById(id);
  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  };

  const state = {
    projects: [],
    tasks: [],
    rooms: [],
    selectedId: '',
    selectedTask: null,
    projectFilter: '',
    showDone: false,
  };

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

  function populateProjectSelects() {
    const filter = $('tb-project-filter');
    const prev = filter.value;
    filter.textContent = '';
    filter.appendChild(new Option('All projects', ''));
    for (const p of state.projects) {
      filter.appendChild(new Option(p.name, p.id));
    }
    filter.value = state.projects.some(p => p.id === prev) ? prev : '';

    const taskDlg = $('tb-task-dialog');
    const tfProj = $('tf-project');
    const tfParent = $('tf-parent');
    if (!taskDlg || !taskDlg.open) {
      tfProj.textContent = '';
      tfProj.appendChild(new Option('(No project)', ''));
      for (const p of state.projects) {
        tfProj.appendChild(new Option(p.name, p.id));
      }
      tfProj.value = state.projectFilter && state.projects.some(p => p.id === state.projectFilter)
        ? state.projectFilter
        : '';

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
    for (const t of state.tasks) {
      counts[t.computed_state] = (counts[t.computed_state] || 0) + 1;
    }
    const order = [
      ['needs_you', 'Needs you'],
      ['working', 'Working'],
      ['waiting', 'Waiting'],
      ['paused', 'Paused'],
      ['unknown', 'Unknown'],
      ['idle', 'Idle'],
      ['resting', 'Resting'],
      ['done', 'Done'],
    ];
    for (const [key, label] of order) {
      if (!counts[key]) continue;
      box.appendChild(el('span', 'tb-summary-chip', `${label}: ${counts[key]}`));
    }
    if (!state.tasks.length) {
      box.appendChild(el('span', 'tb-summary-chip', 'No tasks yet'));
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
      ordered.push({ task: root, isChild: false });
      for (const ch of children.get(root.id) || []) {
        ordered.push({ task: ch, isChild: true });
      }
    }
    return ordered;
  }

  function renderTaskList() {
    const list = $('tb-task-list');
    list.textContent = '';
    renderSummary();
    const items = orderTasksWithChildren(state.tasks);
    if (!items.length) {
      list.appendChild(el('div', 'tb-empty', 'Create a task with "+ Task" to get started.'));
      return;
    }
    for (const { task, isChild } of items) {
      const btn = el('button', 'tb-row' + (isChild ? ' is-child' : '') + (task.id === state.selectedId ? ' is-selected' : ''));
      btn.type = 'button';
      btn.onclick = () => selectTask(task.id);

      const top = el('div', 'tb-row-top');
      top.appendChild(el('span', 'tb-row-title', task.title));
      top.appendChild(el('span', `tb-badge state-${task.computed_state}`, task.state_label || task.computed_state));

      const meta = el('div', 'tb-row-meta');
      const pName = projectName(task.project_id);
      if (pName) meta.appendChild(el('span', '', pName));
      if (task.waiting_on) meta.appendChild(el('span', '', `Waiting: ${task.waiting_on}`));
      if (task.room_name) meta.appendChild(el('span', '', `Room: ${task.room_name}`));
      if (Array.isArray(task.remaining) && task.remaining.length) {
        meta.appendChild(el('span', '', `Remaining: ${task.remaining.length}`));
      }
      if (Array.isArray(task.asks) && task.asks.length) {
        meta.appendChild(el('span', '', `Ask(s): ${task.asks.length}`));
      }

      btn.append(top, meta);
      list.appendChild(btn);
    }
  }

  async function selectTask(taskId) {
    state.selectedId = taskId;
    renderTaskList();
    try {
      const data = await apiGet(`api/board/task?id=${encodeURIComponent(taskId)}`);
      state.selectedTask = data.task;
      renderDetail();
      if (window.matchMedia && window.matchMedia('(max-width: 760px)').matches) {
        const detailEl = $('tb-detail');
        if (detailEl && detailEl.scrollIntoView) {
          detailEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
      }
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
      try {
        sessionStorage.setItem('roomdeck-draft:' + opened.room, reqText);
      } catch {}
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

    if (Array.isArray(task.state_reasons) && task.state_reasons.length) {
      body.appendChild(el('div', 'tb-row-meta', task.state_reasons.join(' · ')));
    }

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
      } catch {
        showError('Clipboard unavailable');
      }
    };
    actions.appendChild(copyBtn);

    const liveRooms = Array.isArray(task.live_rooms) ? task.live_rooms : [];
    for (const lr of liveRooms) {
      if (!lr || !lr.name) continue;
      const openRoom = el('a', 'tb-btn', `Open ${lr.name}`);
      const refQuery = lr.ref ? `&ref=${encodeURIComponent(lr.ref)}` : '';
      openRoom.href = `./?from=board&room=${encodeURIComponent(lr.name)}${refQuery}`;
      actions.appendChild(openRoom);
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
          try {
            await apiPost('api/asks/decide', { id: a.id, decision: 'yes' });
            await refresh();
            await selectTask(task.id);
          } catch (err) { showError(err.message); }
        };
        const noBtn = el('button', 'tb-btn', 'No');
        noBtn.type = 'button';
        noBtn.onclick = async () => {
          try {
            await apiPost('api/asks/decide', { id: a.id, decision: 'no' });
            await refresh();
            await selectTask(task.id);
          } catch (err) { showError(err.message); }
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
    for (const st of ['open', 'waiting', 'paused', 'resting', 'done']) {
      statusSel.appendChild(new Option(st, st));
    }
    statusSel.value = task.status || 'open';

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
      renderTaskList();
      showError('');
    } catch (err) {
      showError(err.message);
    }
  }

  $('tb-project-filter').onchange = e => {
    state.projectFilter = e.target.value;
    refresh();
  };
  $('tb-show-done').onchange = e => {
    state.showDone = e.target.checked;
    refresh();
  };
  $('tb-new-task-btn').onclick = () => {
    populateProjectSelects();
    $('tb-task-dialog').showModal();
  };
  $('tf-cancel').onclick = () => $('tb-task-dialog').close();
  $('tb-task-form').onsubmit = async ev => {
    ev.preventDefault();
    try {
      const res = await apiPost('api/board/tasks', {
        title: $('tf-title').value,
        project_id: $('tf-project').value,
        parent_id: $('tf-parent').value,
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
    const wantProject = sp.get('project') || '';
    const wantTask = sp.get('task') || '';
    if (wantProject && state.projects.some(p => p.id === wantProject)) {
      state.projectFilter = wantProject;
      const filterEl = $('tb-project-filter');
      if (filterEl) filterEl.value = wantProject;
      await refresh();
    }
    if (wantTask && state.tasks.some(t => t.id === wantTask)) {
      await selectTask(wantTask);
    } else if (wantTask && !state.showDone) {
      // Check if task exists via direct lookup without mutating filter unnecessarily
      try {
        const res = await apiGet(`api/board/task?id=${encodeURIComponent(wantTask)}`);
        if (res.task) {
          state.selectedId = res.task.id;
          state.selectedTask = res.task;
          renderTaskList();
          renderDetail();
        }
      } catch {}
    }
  }

  refresh().then(() => applyInitialDeepLink());
  setInterval(() => { if (!document.hidden) refresh(); }, 5000);
})();
