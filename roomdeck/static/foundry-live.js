'use strict';

globalThis.FoundryLive = (() => {
  const LANES = [
    ['waiting', 'Waiting'],
    ['plan', 'Plan'],
    ['build', 'Build'],
    ['review', 'Review'],
    ['done', 'Done'],
  ];

  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  };

  function fmtDate(val, isCalendar = false) {
    if (globalThis.RoomDisplay && typeof RoomDisplay.formatDateYMD === 'function') {
      return RoomDisplay.formatDateYMD(val, { isCalendar });
    }
    return String(val || '').slice(0, 10);
  }

  function renderAnchors(data, onOpenRoom) {
    const bar = el('div', 'fn-anchors');
    const items = [];
    if (data.you) items.push({ label: 'You', info: data.you });
    if (data.conductor && data.conductor.shown) items.push({ label: 'Conductor', info: data.conductor });
    for (const { label, info } of items) {
      const chip = el('button', 'fn-anchor');
      chip.type = 'button';
      const dot = el('span', 'fn-dot' + (info.state === 'working' ? ' is-working' : info.state === 'approval' ? ' is-approval' : info.state === 'input' ? ' is-input' : ''));
      chip.append(dot, el('span', '', `${label}: ${info.running ? info.state : 'stopped'}`));
      if (info.running && info.room) {
        chip.onclick = () => onOpenRoom(info.room, info.ref || '');
      }
      bar.appendChild(chip);
    }
    return bar;
  }

  function renderCard(node, onSelect) {
    const isMoving = node.lane === 'build' || node.lane === 'plan' || (node.lane === 'review' && node.mark !== 'Needs you');
    const cls = 'fn-card'
      + (node.mark === 'Needs you' ? ' is-needs' : node.lane === 'done' ? ' is-done' : isMoving ? ' is-moving' : '');
    const card = el('button', cls);
    card.type = 'button';
    card.onclick = () => onSelect(node);
    card.appendChild(el('div', 'fn-card-title', node.title || node.id));
    const meta = el('div', 'fn-card-meta');
    if (node.mark) meta.appendChild(el('span', 'fn-mark', node.mark));
    if (Array.isArray(node.rooms) && node.rooms.length) {
      meta.appendChild(el('span', '', node.rooms.join(', ')));
    }
    if (node.due) {
      meta.appendChild(el('span', node.late ? 'fn-mark is-late' : '', `${node.late ? 'Overdue ' : 'Due '}${fmtDate(node.due, true)}`));
    }
    if (meta.childNodes.length) card.appendChild(meta);
    return card;
  }

  function render(container, data, { projectFilter, onSelect, onOpenRoom }) {
    container.textContent = '';
    container.appendChild(renderAnchors(data, onOpenRoom));

    const flow = data.flow || { nodes: [], done: [], cols: {}, more: false };
    const nodes = (flow.nodes || []).filter(n => !projectFilter || n.project === projectFilter);
    const doneRows = (flow.done || []).filter(d => !projectFilter || d.project === projectFilter);
    const projects = (data.projects || []).filter(p => !projectFilter || p.id === projectFilter);
    const projRooms = new Map((data.projectRooms || []).map(pr => [pr.project, pr]));

    const bandIds = [...new Set([
      ...projects.map(p => p.id),
      ...nodes.map(n => n.project || ''),
    ])];
    if (!bandIds.length && !nodes.length) {
      container.appendChild(el('div', 'fn-empty', 'No active projects or rooms right now.'));
      return;
    }

    const grid = el('div', 'fn-live-grid');
    const head = el('div', 'fn-lane-head');
    head.appendChild(el('div', '', 'Projects'));
    for (const [, label] of LANES) head.appendChild(el('div', '', label));
    grid.appendChild(head);

    for (const pid of bandIds) {
      const proj = projects.find(p => p.id === pid);
      const pr = projRooms.get(pid);
      const band = el('div', 'fn-band');

      const projCol = el('div', 'fn-band-proj');
      projCol.appendChild(el('div', 'fn-proj-name', proj ? proj.name : (pid || 'Standalone')));
      const parts = [];
      if (pr) parts.push(`Room: ${pr.state}`);
      if (pr && pr.pausedJobs) parts.push(`Paused: ${pr.pausedJobs}`);
      if (proj && typeof proj.openTasks === 'number') parts.push(`Open: ${proj.openTasks}`);
      if (parts.length) projCol.appendChild(el('div', 'fn-proj-meta', parts.join(' · ')));
      band.appendChild(projCol);

      const bandNodes = nodes.filter(n => (n.project || '') === pid);
      const bandDone = doneRows.filter(d => (d.project || '') === pid).slice(0, 6);

      for (const [laneKey] of LANES) {
        const cell = el('div', 'fn-cell' + (laneKey === 'done' ? ' fn-cell-done' : ''));
        if (laneKey === 'done') {
          for (const d of bandDone) {
            const c = renderCard({
              id: d.id,
              title: d.title,
              project: d.project,
              col: 'done',
              lane: 'done',
              mark: d.estimated ? 'about' : '',
              rooms: [],
              due: '',
              late: false,
            }, onSelect);
            cell.appendChild(c);
          }
        } else {
          for (const n of bandNodes.filter(item => item.lane === laneKey)) {
            cell.appendChild(renderCard(n, onSelect));
          }
        }
        band.appendChild(cell);
      }
      grid.appendChild(band);
    }

    container.appendChild(grid);
  }

  return { LANES, render };
})();
