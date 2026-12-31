'use strict';

globalThis.FoundrySide = (() => {
  const $ = id => document.getElementById(id);
  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  };

  let state = {
    open: false,
    tab: 'details',
    node: null,
    activeRoomKey: '',
    remindQuery: '',
    data: null,
  };

  function roomLookup(name) {
    const rows = state.data?.rooms || [];
    const hit = rows.find(r => r.name === name);
    if (hit) return hit;
    if (state.data?.you?.room === name) return state.data.you;
    if (state.data?.conductor?.running && name === 'conductor') return { name: 'conductor', ref: state.data.conductor.ref || '', state: state.data.conductor.state };
    return null;
  }

  function show() {
    $('fn-side').hidden = !state.open;
  }

  function setTab(tab) {
    state.tab = ['details', 'room', 'remind'].includes(tab) ? tab : 'details';
    $('fn-tab-details').setAttribute('aria-selected', String(state.tab === 'details'));
    $('fn-tab-room').setAttribute('aria-selected', String(state.tab === 'room'));
    $('fn-tab-remind').setAttribute('aria-selected', String(state.tab === 'remind'));
    $('fn-pane-details').hidden = state.tab !== 'details';
    $('fn-pane-room').hidden = state.tab !== 'room';
    $('fn-pane-remind').hidden = state.tab !== 'remind';
    if (state.tab === 'room') syncRoomFrame();
    if (state.tab === 'remind') syncRemindFrame();
  }

  function renderDetails() {
    const pane = $('fn-pane-details');
    pane.textContent = '';
    const node = state.node;
    if (!node) {
      pane.appendChild(el('div', 'fn-empty', 'Select a card to inspect details.'));
      return;
    }
    const list = el('div', 'fn-detail-list');
    const row = (k, v) => {
      const r = el('div', 'fn-detail-row');
      r.append(el('span', 'fn-detail-key', k), el('span', '', v));
      return r;
    };
    list.appendChild(row('Title', node.title || node.id));
    if (node.col) list.appendChild(row('Column', node.col));
    if (node.lane) list.appendChild(row('Lane', node.lane));
    if (node.mark) list.appendChild(row('Mark', node.mark));
    if (node.due) list.appendChild(row('Due', node.due));
    if (Array.isArray(node.rooms) && node.rooms.length) {
      list.appendChild(row('Rooms', node.rooms.join(', ')));
      const first = roomLookup(node.rooms[0]);
      if (first?.client) list.appendChild(row('Client', first.client));
      if (first?.model) list.appendChild(row('Model', first.model));
    }
    pane.appendChild(list);

    const actions = el('div', 'fn-detail-actions');
    if (Array.isArray(node.rooms) && node.rooms.length) {
      const openRoomBtn = el('button', 'fn-link-btn', 'Open Room');
      openRoomBtn.type = 'button';
      openRoomBtn.onclick = () => setTab('room');
      actions.appendChild(openRoomBtn);
    }
    if (node.id && !String(node.id).startsWith('room:')) {
      const tbLink = el('a', 'fn-link-btn', 'Open in TaskBoard');
      tbLink.href = `board?task=${encodeURIComponent(node.id)}`;
      actions.appendChild(tbLink);
    }
    if (Array.isArray(node.rooms) && node.rooms[0]) {
      const info = roomLookup(node.rooms[0]);
      const deckLink = el('a', 'fn-link-btn', 'Open in Deck');
      const refQ = info?.ref ? `&ref=${encodeURIComponent(info.ref)}` : '';
      deckLink.href = `./?room=${encodeURIComponent(node.rooms[0])}${refQ}`;
      actions.appendChild(deckLink);
    }
    pane.appendChild(actions);
  }

  function syncRoomFrame() {
    const chips = $('fn-room-chips');
    const host = $('fn-room-host');
    chips.textContent = '';
    const roomNames = Array.isArray(state.node?.rooms) ? state.node.rooms : [];
    if (!roomNames.length) {
      host.textContent = '';
      host.appendChild(el('div', 'fn-empty', 'No live room linked.'));
      state.activeRoomKey = '';
      return;
    }
    const items = roomNames.map(name => {
      const info = roomLookup(name);
      return { name, ref: info?.ref || '', state: info?.state || '' };
    });
    items.sort((a, b) => (a.state === 'working' ? -1 : 0) - (b.state === 'working' ? -1 : 0));
    const active = items.find(i => `${i.name}:${i.ref}` === state.activeRoomKey) || items[0];
    state.activeRoomKey = `${active.name}:${active.ref}`;
    for (const item of items) {
      const key = `${item.name}:${item.ref}`;
      const b = el('button', 'fn-chip' + (key === state.activeRoomKey ? ' is-active' : ''), item.name);
      b.type = 'button';
      b.onclick = () => {
        state.activeRoomKey = key;
        syncRoomFrame();
      };
      chips.appendChild(b);
    }
    const existing = host.querySelector('iframe');
    if (existing && existing.dataset.key === state.activeRoomKey) return;
    host.textContent = '';
    const frame = document.createElement('iframe');
    frame.className = 'fn-iframe';
    frame.dataset.key = state.activeRoomKey;
    const refQ = active.ref ? `&ref=${encodeURIComponent(active.ref)}` : '';
    frame.src = `./?embed=room&room=${encodeURIComponent(active.name)}${refQ}`;
    frame.title = `Room ${active.name}`;
    host.appendChild(frame);
  }

  function syncRemindFrame() {
    const host = $('fn-remind-host');
    const want = state.remindQuery || '';
    const existing = host.querySelector('iframe');
    if (existing && existing.dataset.key === want) return;
    host.textContent = '';
    const frame = document.createElement('iframe');
    frame.className = 'fn-iframe';
    frame.dataset.key = want;
    frame.src = `./?embed=remind${want ? '&' + want : ''}`;
    frame.title = 'Remind';
    host.appendChild(frame);
  }

  function openNode(node, data, tab = 'details') {
    state.open = true;
    state.node = node;
    state.data = data;
    show();
    renderDetails();
    setTab(tab);
  }

  function openRoom(name, ref, data) {
    state.open = true;
    state.data = data;
    state.node = { id: `room:${name}`, title: name, rooms: [name] };
    state.activeRoomKey = `${name}:${ref || ''}`;
    show();
    renderDetails();
    setTab('room');
  }

  function openRemind(query, data) {
    state.open = true;
    state.data = data;
    state.remindQuery = query || '';
    show();
    setTab('remind');
  }

  function close() {
    state.open = false;
    state.activeRoomKey = '';
    $('fn-room-host').textContent = '';
    $('fn-remind-host').textContent = '';
    show();
  }

  function updateData(data) {
    state.data = data;
  }

  function bind() {
    $('fn-tab-details').onclick = () => setTab('details');
    $('fn-tab-room').onclick = () => setTab('room');
    $('fn-tab-remind').onclick = () => setTab('remind');
    $('fn-side-close').onclick = close;
  }

  return { bind, openNode, openRoom, openRemind, close, updateData };
})();
