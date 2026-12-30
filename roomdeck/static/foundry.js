'use strict';

(() => {
  const SVG_NS = 'http://www.w3.org/2000/svg';
  const POLL_MS = 5000;

  const $ = id => document.getElementById(id);
  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  };
  const svgEl = (tag, attrs) => {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      node.setAttribute(k, String(v));
    }
    return node;
  };

  let lastData = null;
  let lastGoodAt = '';
  let lastOpener = null;
  let pollTimer = null;
  let inFlight = false;
  let fatalMode = '';

  const STATE_META = {
    needs_you: { label: 'Needs you', shape: 'diamond' },
    setup: { label: 'Open to finish setup', shape: 'diamond' },
    working: { label: 'Working', shape: 'circle' },
    starting: { label: 'Starting', shape: 'ring' },
    input: { label: 'Idle', shape: 'hollow' },
    idle: { label: 'Idle', shape: 'hollow' },
    standby: { label: 'Idle', shape: 'hollow' },
    resting: { label: 'Resting', shape: 'dashed' },
    failed: { label: 'Failed', shape: 'triangle' },
    ended: { label: 'Ended', shape: 'square' },
    stopped: { label: 'Not running', shape: 'dashed' },
    unknown: { label: 'Unknown', shape: 'ring' },
  };

  function makeShapeIcon(shape) {
    const svg = svgEl('svg', { width: 10, height: 10, viewBox: '0 0 12 12', class: 'fn-shape', 'aria-hidden': 'true' });
    if (shape === 'diamond') {
      svg.appendChild(svgEl('polygon', { points: '6,1 11,6 6,11 1,6', fill: 'currentColor' }));
    } else if (shape === 'circle') {
      svg.appendChild(svgEl('circle', { cx: 6, cy: 6, r: 4.5, fill: 'currentColor' }));
    } else if (shape === 'hollow') {
      svg.appendChild(svgEl('circle', { cx: 6, cy: 6, r: 4, fill: 'none', stroke: 'currentColor', 'stroke-width': 1.8 }));
    } else if (shape === 'triangle') {
      svg.appendChild(svgEl('polygon', { points: '6,1 11,10.5 1,10.5', fill: 'currentColor' }));
    } else if (shape === 'square') {
      svg.appendChild(svgEl('rect', { x: 2, y: 2, width: 8, height: 8, rx: 1.5, fill: 'currentColor' }));
    } else if (shape === 'dashed') {
      svg.appendChild(svgEl('circle', {
        cx: 6, cy: 6, r: 4, fill: 'none', stroke: 'currentColor', 'stroke-width': 1.5, 'stroke-dasharray': '2.2 2.2',
      }));
    } else {
      svg.appendChild(svgEl('circle', { cx: 6, cy: 6, r: 4, fill: 'none', stroke: 'currentColor', 'stroke-width': 1.5 }));
      svg.appendChild(svgEl('circle', { cx: 6, cy: 6, r: 1.4, fill: 'currentColor' }));
    }
    return svg;
  }

  function makeBellIcon() {
    const svg = svgEl('svg', {
      width: 11, height: 11, viewBox: '0 0 24 24', fill: 'none',
      stroke: 'currentColor', 'stroke-width': 2.2, 'stroke-linecap': 'round',
      'stroke-linejoin': 'round', 'aria-hidden': 'true',
    });
    svg.appendChild(svgEl('path', { d: 'M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9' }));
    svg.appendChild(svgEl('path', { d: 'M13.73 21a2 2 0 0 1-3.46 0' }));
    return svg;
  }

  function formatTime(iso) {
    if (!iso) return '';
    try {
      const d = new Date(iso);
      if (Number.isNaN(d.getTime())) return iso;
      return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    } catch {
      return iso;
    }
  }

  function normalizeStateKey(rawState, hasRemind) {
    if (hasRemind || rawState === 'approval') return 'needs_you';
    if (rawState === 'setup') return 'setup';
    if (rawState === 'starting') return 'starting';
    if (rawState === 'resting') return 'resting';
    if (rawState === 'working') return 'working';
    if (rawState === 'input' || rawState === 'idle' || rawState === 'standby') return 'idle';
    if (rawState === 'failed') return 'failed';
    if (rawState === 'ended') return 'ended';
    if (rawState === 'stopped') return 'stopped';
    return 'unknown';
  }

  function makeStateTag(stateKey) {
    const meta = STATE_META[stateKey] || STATE_META.unknown;
    const tag = el('span', `fn-state-tag state-${stateKey}`);
    tag.append(makeShapeIcon(meta.shape), el('span', '', meta.label));
    return tag;
  }

  function makeBellBadge(count) {
    const badge = el('span', 'fn-bell-badge');
    badge.setAttribute('aria-label', `${count} waiting`);
    badge.append(makeBellIcon(), el('span', '', String(count)));
    return badge;
  }

  function remindHref(item) {
    if (!item) return './?from=foundry&view=remind';
    if (item.kind === 'decision') {
      return './?from=foundry&view=remind';
    }
    if (item.kind === 'question' && item.id) {
      return `./?from=foundry&ask=${encodeURIComponent(item.id)}`;
    }
    if (item.room && item.ref) {
      return `./?from=foundry&room=${encodeURIComponent(item.room)}&ref=${encodeURIComponent(item.ref)}`;
    }
    return './?from=foundry&view=remind';
  }

  function makeKv(label, value) {
    const row = el('div', 'fn-kv');
    row.append(el('span', 'fn-kv-label', label), el('span', 'fn-kv-value', value));
    return row;
  }

  function openDialog(title, bodyNodes, actionNodes, opener) {
    const dlg = $('fn-dialog');
    lastOpener = opener || document.activeElement;
    $('fn-dlg-title').textContent = title;
    const body = $('fn-dlg-body');
    const actions = $('fn-dlg-actions');
    body.textContent = '';
    actions.textContent = '';
    for (const n of bodyNodes) body.appendChild(n);
    for (const a of actionNodes) actions.appendChild(a);
    const closeBtn = el('button', 'fn-btn', 'Close');
    closeBtn.type = 'button';
    closeBtn.onclick = () => dlg.close();
    actions.appendChild(closeBtn);
    if (!dlg.open) dlg.showModal();
  }

  function restoreFocus() {
    if (lastOpener && typeof lastOpener.focus === 'function' && lastOpener.isConnected) {
      lastOpener.focus();
    }
    lastOpener = null;
  }

  function openAnchorDialog(role, info, reminds, opener) {
    const label = role === 'main' ? 'You' : 'Conductor';
    const isRunning = Boolean(info && info.running);
    const hasRemind = reminds.length > 0;
    const stKey = isRunning ? normalizeStateKey(info.state, hasRemind) : 'stopped';
    const body = [
      makeKv('Role', label),
      makeKv('Room', role),
      makeKv('State', (STATE_META[stKey] || STATE_META.unknown).label),
    ];
    if (reminds.length) {
      for (const item of reminds) {
        const card = el('div', 'fn-remind-item');
        const head = el('div', 'fn-remind-item-head');
        head.append(el('span', 'fn-remind-kind', item.kind), el('span', '', item.room || role));
        card.append(head, el('div', 'fn-remind-text', item.text));
        const btn = el('a', 'fn-btn primary', 'Reply in Deck');
        btn.href = remindHref(item);
        card.appendChild(btn);
        body.push(card);
      }
    }
    const actions = [];
    if (isRunning && info.ref) {
      const a = el('a', 'fn-btn primary', 'Open in Deck');
      a.href = `./?from=foundry&room=${encodeURIComponent(role)}&ref=${encodeURIComponent(info.ref)}`;
      actions.push(a);
    } else if (!isRunning) {
      const a = el('a', 'fn-btn primary', 'Wake & Open');
      a.href = `./?from=foundry&start=${encodeURIComponent(role)}`;
      actions.push(a);
    }
    openDialog(label, body, actions, opener);
  }

  function openRoomDialog(r, boardStatus, projectMap, reminds, opener) {
    const stKey = normalizeStateKey(r.state, reminds.length > 0);
    const body = [
      makeKv('Room', r.name),
      makeKv('State', (STATE_META[stKey] || STATE_META.unknown).label),
    ];
    if (r.client) body.push(makeKv('Client', r.client));
    if (r.model) body.push(makeKv('Model', r.effort ? `${r.model} (${r.effort})` : r.model));
    if (r.project && projectMap.has(r.project)) {
      body.push(makeKv('Project', projectMap.get(r.project).name));
    }
    if (reminds.length) {
      for (const item of reminds) {
        const card = el('div', 'fn-remind-item');
        const head = el('div', 'fn-remind-item-head');
        head.append(el('span', 'fn-remind-kind', item.kind), el('span', '', r.name));
        card.append(head, el('div', 'fn-remind-text', item.text));
        const btn = el('a', 'fn-btn primary', 'Reply in Deck');
        btn.href = remindHref(item);
        card.appendChild(btn);
        body.push(card);
      }
    }
    const actions = [];
    if (r.ref) {
      const openDeck = el('a', 'fn-btn primary', 'Open in Deck');
      openDeck.href = `./?from=foundry&room=${encodeURIComponent(r.name)}&ref=${encodeURIComponent(r.ref)}`;
      actions.push(openDeck);
    }
    if (boardStatus === 'ok' && r.task) {
      const openBoard = el('a', 'fn-btn', 'Open in TaskBoard');
      openBoard.href = `board?task=${encodeURIComponent(r.task)}`;
      actions.push(openBoard);
    }
    openDialog(r.title || r.name, body, actions, opener);
  }

  function openProjectDialog(proj, pjRoom, roomCount, reminds, boardStatus, opener) {
    const body = [
      makeKv('Project', proj.name),
      makeKv('Open tasks', String(proj.openTasks || 0)),
      makeKv('Live workers', String(roomCount)),
    ];
    if (pjRoom) {
      const pjKey = normalizeStateKey(pjRoom.state, reminds.length > 0);
      body.push(makeKv('Room state', (STATE_META[pjKey] || STATE_META.unknown).label));
      if (pjRoom.pausedJobs > 0) {
        body.push(makeKv('Paused jobs', String(pjRoom.pausedJobs)));
      }
      if (pjRoom.questions > 0) {
        body.push(makeKv('Questions', String(pjRoom.questions)));
      }
    }
    if (reminds.length) {
      for (const item of reminds) {
        const card = el('div', 'fn-remind-item');
        const head = el('div', 'fn-remind-item-head');
        head.append(el('span', 'fn-remind-kind', item.kind), el('span', '', item.room || ''));
        card.append(head, el('div', 'fn-remind-text', item.text));
        const btn = el('a', 'fn-btn primary', 'Reply in Deck');
        btn.href = remindHref(item);
        card.appendChild(btn);
        body.push(card);
      }
    }
    const actions = [];
    if (pjRoom && (pjRoom.state === 'resting' || pjRoom.state === 'setup')) {
      const wakeLink = el('a', 'fn-btn primary', pjRoom.state === 'setup' ? 'Open to finish setup' : 'Wake');
      wakeLink.href = `./?from=foundry&wake=${encodeURIComponent(proj.id)}`;
      actions.push(wakeLink);
    }
    if (boardStatus === 'ok') {
      const openBoard = el('a', pjRoom && pjRoom.state === 'resting' ? 'fn-btn' : 'fn-btn primary', 'Open in TaskBoard');
      openBoard.href = `board?project=${encodeURIComponent(proj.id)}`;
      actions.push(openBoard);
    }
    openDialog(proj.name, body, actions, opener);
  }

  function openRemindDialog(data, opener) {
    const reminds = Array.isArray(data && data.reminds) ? data.reminds : [];
    const body = [];
    if (!reminds.length) {
      body.push(el('p', '', 'Nothing waiting right now.'));
    } else {
      for (const item of reminds) {
        const card = el('div', 'fn-remind-item');
        const head = el('div', 'fn-remind-item-head');
        head.append(el('span', 'fn-remind-kind', item.kind), el('span', '', item.room || ''));
        card.append(head, el('div', 'fn-remind-text', item.text));
        const btn = el('a', 'fn-btn primary', 'Reply in Deck');
        btn.href = remindHref(item);
        card.appendChild(btn);
        body.push(card);
      }
    }
    openDialog(`Remind (${reminds.length})`, body, [], opener);
  }

  function showFatalNotice(title, message, codeText) {
    const notice = $('fn-notice');
    const stage = $('fn-stage');
    notice.textContent = '';
    notice.appendChild(el('h2', '', title));
    notice.appendChild(el('p', '', message));
    if (codeText) {
      const p = el('p', '');
      p.appendChild(el('code', '', codeText));
      notice.appendChild(p);
    }
    const back = el('a', 'fn-btn primary', 'Open Deck');
    back.href = './?from=foundry';
    notice.appendChild(back);
    notice.hidden = false;
    stage.hidden = true;
    $('fn-banner').hidden = true;
    $('fn-updated').textContent = fatalMode === 'off' ? 'Off' : 'Unavailable';
  }

  function renderBanner(msg) {
    const box = $('fn-banner');
    box.textContent = msg || '';
    box.hidden = !msg;
  }

  function drawLines() {
    const svg = $('fn-lines');
    const stage = $('fn-stage');
    if (!svg || !stage || stage.hidden) return;
    svg.textContent = '';
    if (window.innerWidth < 1100) return;

    const sRect = stage.getBoundingClientRect();
    svg.setAttribute('viewBox', `0 0 ${Math.max(1, sRect.width)} ${Math.max(1, sRect.height)}`);

    const youEl = stage.querySelector('[data-node="you"]');
    const condEl = stage.querySelector('[data-node="conductor"]');
    const trunkSource = condEl || youEl;
    if (!youEl || !trunkSource) return;

    const centerRight = node => {
      const r = node.getBoundingClientRect();
      return { x: r.right - sRect.left, y: r.top - sRect.top + r.height / 2 };
    };
    const centerLeft = node => {
      const r = node.getBoundingClientRect();
      return { x: r.left - sRect.left, y: r.top - sRect.top + r.height / 2 };
    };

    const addPath = (d, working) => {
      svg.appendChild(svgEl('path', { d, class: working ? 'fn-edge is-working' : 'fn-edge' }));
    };

    const hasWorkingAnywhere = Boolean(stage.querySelector('[data-working="1"]'));

    if (condEl) {
      const p1 = centerRight(youEl);
      const p2 = centerLeft(condEl);
      const midX = (p1.x + p2.x) / 2;
      addPath(`M ${p1.x} ${p1.y} L ${midX} ${p1.y} L ${midX} ${p2.y} L ${p2.x} ${p2.y}`, hasWorkingAnywhere);
    }

    const firstColCards = list => {
      if (!list.length) return [];
      const minLeft = Math.min(...list.map(n => n.getBoundingClientRect().left));
      return list.filter(n => Math.abs(n.getBoundingClientRect().left - minLeft) < 8);
    };

    const allTargets = [...stage.querySelectorAll('[data-trunk-target="1"]')];
    if (!allTargets.length) return;
    // Connect only leftmost targets in each column so trunk lines never run behind cards.
    const projAndEmpty = allTargets.filter(n => n.dataset.roomCard !== '1');
    const standaloneRooms = allTargets.filter(n => n.dataset.roomCard === '1');
    const targets = [...projAndEmpty, ...firstColCards(standaloneRooms)];

    const srcPt = centerRight(trunkSource);
    const trunkX = srcPt.x + 28;
    for (const target of targets) {
      const tPt = centerLeft(target);
      const working = target.dataset.working === '1' || Boolean(target.closest('.fn-group')?.querySelector('[data-working="1"]'));
      addPath(`M ${srcPt.x} ${srcPt.y} L ${trunkX} ${srcPt.y} L ${trunkX} ${tPt.y} L ${tPt.x} ${tPt.y}`, working);
    }

    for (const projCard of stage.querySelectorAll('[data-project-id]')) {
      const group = projCard.closest('.fn-group');
      if (!group) continue;
      const roomCards = firstColCards([...group.querySelectorAll('[data-room-card="1"]')]);
      if (!roomCards.length) continue;
      const pPt = centerRight(projCard);
      const branchX = pPt.x + 28;
      for (const rc of roomCards) {
        const rPt = centerLeft(rc);
        addPath(
          `M ${pPt.x} ${pPt.y} L ${branchX} ${pPt.y} L ${branchX} ${rPt.y} L ${rPt.x} ${rPt.y}`,
          rc.dataset.working === '1',
        );
      }
    }
  }

  function renderData(data) {
    lastData = data;
    lastGoodAt = formatTime(data.at);
    $('fn-notice').hidden = true;
    $('fn-stage').hidden = false;
    $('fn-stage').classList.remove('is-stale');
    renderBanner('');

    const rooms = Array.isArray(data.rooms) ? data.rooms : [];
    const projects = Array.isArray(data.projects) ? data.projects : [];
    const projectRooms = Array.isArray(data.projectRooms) ? data.projectRooms : [];
    const reminds = Array.isArray(data.reminds) ? data.reminds : [];
    const projectMap = new Map(projects.map(p => [p.id, p]));
    const pjRoomMap = new Map(projectRooms.map(pj => [pj.project, pj]));

    const workingCount = rooms.filter(r => r.state === 'working').length;
    $('fn-working-count').textContent = `${workingCount} working`;
    $('fn-board-warn').hidden = data.taskboard !== 'error';
    $('fn-updated').textContent = lastGoodAt ? `Updated ${lastGoodAt}` : 'Updated';

    const remindBtn = $('fn-remind-btn');
    $('fn-remind-count').textContent = String(reminds.length);
    remindBtn.hidden = reminds.length === 0;
    remindBtn.onclick = () => openRemindDialog(data, remindBtn);

    const remindsByRoom = new Map();
    const remindsByProject = new Map();
    for (const item of reminds) {
      if (item.room) {
        if (!remindsByRoom.has(item.room)) remindsByRoom.set(item.room, []);
        remindsByRoom.get(item.room).push(item);
      }
      if (item.project) {
        if (!remindsByProject.has(item.project)) remindsByProject.set(item.project, []);
        remindsByProject.get(item.project).push(item);
      }
    }

    const showConductor = Boolean(data.conductor && data.conductor.shown);
    const graph = $('fn-graph');
    graph.textContent = '';
    graph.classList.toggle('no-conductor', !showConductor);

    const anchors = el('div', 'fn-anchors');

    // You card
    const youReminds = remindsByRoom.get('main') || [];
    const youKey = data.you?.running ? normalizeStateKey(data.you.state, youReminds.length > 0) : 'stopped';
    const youCard = el('button', `fn-card is-anchor fn-slot-you state-${youKey}`);
    youCard.type = 'button';
    youCard.dataset.node = 'you';
    const youHead = el('div', 'fn-card-head');
    youHead.appendChild(el('span', 'fn-card-title', 'You'));
    if (youReminds.length) youHead.appendChild(makeBellBadge(youReminds.length));
    const youMeta = el('div', 'fn-card-meta');
    youMeta.append(makeStateTag(youKey), el('span', '', 'main'));
    youCard.append(youHead, youMeta);
    youCard.onclick = () => openAnchorDialog('main', data.you, youReminds, youCard);
    anchors.appendChild(youCard);

    // Conductor card (shown when running or has unreleased jobs)
    if (showConductor) {
      const condReminds = remindsByRoom.get('conductor') || [];
      const condKey = data.conductor?.running ? normalizeStateKey(data.conductor.state, condReminds.length > 0) : 'stopped';
      const condCard = el('button', `fn-card is-anchor fn-slot-conductor state-${condKey}`);
      condCard.type = 'button';
      condCard.dataset.node = 'conductor';
      const condHead = el('div', 'fn-card-head');
      condHead.appendChild(el('span', 'fn-card-title', 'Conductor'));
      if (condReminds.length) condHead.appendChild(makeBellBadge(condReminds.length));
      const condMeta = el('div', 'fn-card-meta');
      condMeta.append(makeStateTag(condKey), el('span', '', 'conductor'));
      condCard.append(condHead, condMeta);
      condCard.onclick = () => openAnchorDialog('conductor', data.conductor, condReminds, condCard);
      anchors.appendChild(condCard);
    }

    graph.appendChild(anchors);

    const groups = el('div', 'fn-groups');

    if (!rooms.length && !projects.length) {
      const empty = el('div', 'fn-empty-box');
      empty.dataset.trunkTarget = '1';
      empty.appendChild(el('p', '', 'No rooms are running'));
      const openDeck = el('a', 'fn-btn primary', 'Open Deck');
      openDeck.href = './?from=foundry';
      empty.appendChild(openDeck);
      groups.appendChild(empty);
      graph.appendChild(groups);
      requestAnimationFrame(drawLines);
      return;
    }

    const roomsByProject = new Map();
    const standalone = [];
    for (const r of rooms) {
      if (r.project && projectMap.has(r.project)) {
        if (!roomsByProject.has(r.project)) roomsByProject.set(r.project, []);
        roomsByProject.get(r.project).push(r);
      } else {
        standalone.push(r);
      }
    }

    const buildRoomCard = (r, isStandalone) => {
      const rReminds = remindsByRoom.get(r.name) || [];
      const stKey = normalizeStateKey(r.state, rReminds.length > 0);
      const card = el('button', `fn-card state-${stKey}`);
      card.type = 'button';
      card.dataset.roomCard = '1';
      if (isStandalone) card.dataset.trunkTarget = '1';
      if (r.state === 'working') card.dataset.working = '1';
      const head = el('div', 'fn-card-head');
      head.appendChild(el('span', 'fn-card-title', r.title || r.name));
      if (rReminds.length) head.appendChild(makeBellBadge(rReminds.length));
      const meta = el('div', 'fn-card-meta');
      meta.appendChild(makeStateTag(stKey));
      meta.appendChild(el('span', '', r.name));
      if (r.client) meta.appendChild(el('span', '', r.client));
      card.append(head, meta);
      card.onclick = () => openRoomDialog(r, data.taskboard, projectMap, rReminds, card);
      return card;
    };

    for (const proj of projects) {
      const group = el('div', 'fn-group');
      const pRooms = roomsByProject.get(proj.id) || [];
      const pReminds = remindsByProject.get(proj.id) || [];
      const pjRoom = pjRoomMap.get(proj.id) || null;
      const pjStateKey = pjRoom ? normalizeStateKey(pjRoom.state, pReminds.length > 0) : '';
      const pCardCls = pjRoom ? `fn-card is-project state-${pjStateKey}` : 'fn-card is-project';
      const pCard = el('button', pCardCls);
      pCard.type = 'button';
      pCard.dataset.projectId = proj.id;
      pCard.dataset.trunkTarget = '1';
      if (pjRoom && pjRoom.state === 'working') pCard.dataset.working = '1';
      const head = el('div', 'fn-card-head');
      head.appendChild(el('span', 'fn-card-title', proj.name));
      const bellCount = pReminds.length;
      if (bellCount > 0) head.appendChild(makeBellBadge(bellCount));
      const meta = el('div', 'fn-card-meta');
      if (pjRoom) meta.appendChild(makeStateTag(pjStateKey));
      meta.appendChild(el('span', '', `${proj.openTasks || 0} open`));
      if (pjRoom && pjRoom.pausedJobs > 0) {
        meta.appendChild(el('span', '', `${pjRoom.pausedJobs} paused`));
      }
      if (pRooms.length) meta.appendChild(el('span', '', `${pRooms.length} live`));
      pCard.append(head, meta);
      pCard.onclick = () => openProjectDialog(proj, pjRoom, pRooms.length, pReminds, data.taskboard, pCard);
      group.appendChild(pCard);

      const roomBox = el('div', 'fn-group-rooms' + (pRooms.length ? '' : ' is-empty'));
      if (pRooms.length) {
        for (const r of pRooms) roomBox.appendChild(buildRoomCard(r, false));
      } else {
        roomBox.appendChild(el('span', 'fn-resting', 'No live workers'));
      }
      group.appendChild(roomBox);
      groups.appendChild(group);
    }

    if (standalone.length) {
      const group = el('div', 'fn-group is-standalone');
      const roomBox = el('div', 'fn-group-rooms');
      for (const r of standalone) roomBox.appendChild(buildRoomCard(r, true));
      group.appendChild(roomBox);
      groups.appendChild(group);
    } else if (!rooms.length) {
      const empty = el('div', 'fn-empty-box');
      empty.appendChild(el('p', '', 'No rooms are running'));
      const openDeck = el('a', 'fn-btn primary', 'Open Deck');
      openDeck.href = './?from=foundry';
      empty.appendChild(openDeck);
      groups.appendChild(empty);
    }

    graph.appendChild(groups);
    requestAnimationFrame(drawLines);
  }

  async function poll() {
    if (inFlight || document.hidden || fatalMode === 'off') return;
    inFlight = true;
    try {
      const res = await fetch('api/foundry', { credentials: 'same-origin' });
      if (res.status === 404) {
        fatalMode = 'off';
        showFatalNotice(
          'Foundry is off',
          'Enable Foundry in config.json and restart RoomDeck.',
          '"foundry": { "enabled": true }',
        );
        return;
      }
      if (res.status === 403) {
        fatalMode = 'forbidden';
        showFatalNotice(
          'RoomDeck refused this address or device',
          'Check site.hosts, site.origins, and site.devices in config.json.',
          '',
        );
        return;
      }
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      fatalMode = '';
      renderData(data);
    } catch {
      if (lastData) {
        $('fn-stage').classList.add('is-stale');
        renderBanner(
          lastGoodAt
            ? `Cannot reach RoomDeck server. Showing last picture from ${lastGoodAt}.`
            : 'Cannot reach RoomDeck server.',
        );
      } else {
        showFatalNotice(
          'Cannot reach RoomDeck server',
          'Make sure RoomDeck is running and try again.',
          '',
        );
      }
    } finally {
      inFlight = false;
    }
  }

  function startPolling() {
    if (pollTimer) clearInterval(pollTimer);
    pollTimer = setInterval(() => {
      if (!document.hidden) poll();
    }, POLL_MS);
  }

  $('fn-dlg-close').onclick = () => $('fn-dialog').close();
  $('fn-dialog').addEventListener('close', restoreFocus);
  $('fn-dialog').addEventListener('click', ev => {
    if (ev.target === $('fn-dialog')) $('fn-dialog').close();
  });
  window.addEventListener('resize', () => requestAnimationFrame(drawLines));
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) poll();
  });

  poll();
  startPolling();
})();
