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

  const LANE_RANK = { plan: 0, build: 1, review: 2, waiting: 3, done: 4 };

  function nodeUrgency(node) {
    if (!node) return 4;
    if (node.mark === 'Needs you') return 0;
    if (node.lane === 'done') return 4;
    const isActiveReview = node.lane === 'review' && node.mark !== 'Needs you' && node.mark !== 'Ready';
    if ((node.lane === 'plan' || node.lane === 'build' || isActiveReview)
      && node.mark !== 'Ready' && node.mark !== 'Unknown' && node.mark !== 'Paused' && node.mark !== 'Resting') {
      return 1;
    }
    if (node.lane !== 'waiting' && node.mark !== 'Paused' && node.mark !== 'Resting') return 2;
    return 3;
  }

  function nodeDueMs(node) {
    const raw = String((node && node.due) || '').trim();
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(raw);
    if (!m) return Infinity;
    return Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  }

  function nodeCmp(a, b) {
    const ua = nodeUrgency(a);
    const ub = nodeUrgency(b);
    if (ua !== ub) return ua - ub;
    const la = LANE_RANK[a.lane] ?? 3;
    const lb = LANE_RANK[b.lane] ?? 3;
    if (la !== lb) return la - lb;
    const da = nodeDueMs(a);
    const db = nodeDueMs(b);
    if (da !== db) return da - db;
    return String(a.id || '').localeCompare(String(b.id || ''));
  }

  function clusterStats(items) {
    let tier = 5;
    let laneRank = 9;
    let due = Infinity;
    let minId = items[0] ? String(items[0].id || '') : '';
    for (const n of items) {
      const u = nodeUrgency(n);
      const lr = LANE_RANK[n.lane] ?? 3;
      if (u < tier) {
        tier = u;
        laneRank = lr;
      } else if (u === tier) {
        laneRank = Math.min(laneRank, lr);
      }
      due = Math.min(due, nodeDueMs(n));
      const nid = String(n.id || '');
      if (nid < minId) minId = nid;
    }
    return { tier, laneRank, due, minId };
  }

  function cmpStats(a, b) {
    if (a.tier !== b.tier) return a.tier - b.tier;
    if (a.tier === 1 || a.tier === 2) {
      if (a.laneRank !== b.laneRank) return a.laneRank - b.laneRank;
    }
    if (a.tier === 3) {
      if (a.due !== b.due) return a.due - b.due;
    }
    return String(a.minId || '').localeCompare(String(b.minId || ''));
  }

  function orderComponent(comp) {
    const inComp = new Set(comp.map(x => x.id));
    const placed = new Set();
    const out = [];
    const sorted = [...comp].sort(nodeCmp);
    const depsOf = n => (Array.isArray(n.after) ? n.after : []);
    const children = id => comp.filter(m => depsOf(m).includes(id)).sort(nodeCmp);
    const ready = n => depsOf(n).every(k => !inComp.has(k) || placed.has(k));
    const visit = n => {
      if (placed.has(n.id) || !ready(n)) return;
      placed.add(n.id);
      out.push(n);
      for (const m of children(n.id)) visit(m);
    };
    for (const n of sorted) visit(n);
    while (out.length < comp.length) {
      const rest = sorted.filter(n => !placed.has(n.id));
      const pick = rest.find(ready) || rest[0];
      placed.add(pick.id);
      out.push(pick);
      for (const m of children(pick.id)) visit(m);
    }
    return out;
  }

  /* Keep intra-project dependency chains contiguous and order clusters by live urgency. */
  function orderBandNodes(list) {
    if (!Array.isArray(list) || list.length <= 1) return Array.isArray(list) ? [...list] : [];
    const byId = new Map(list.map(n => [n.id, n]));
    const adj = new Map(list.map(n => [n.id, new Set()]));
    for (const n of list) {
      const deps = Array.isArray(n.after) ? n.after : [];
      for (const k of deps) {
        if (byId.has(k) && k !== n.id) {
          adj.get(n.id).add(k);
          adj.get(k).add(n.id);
        }
      }
    }
    const seen = new Set();
    const clusters = [];
    for (const n of list) {
      if (seen.has(n.id)) continue;
      const comp = [];
      const stack = [n];
      seen.add(n.id);
      while (stack.length) {
        const cur = stack.pop();
        comp.push(cur);
        for (const nb of adj.get(cur.id)) {
          if (!seen.has(nb)) {
            seen.add(nb);
            stack.push(byId.get(nb));
          }
        }
      }
      const ordered = orderComponent(comp);
      clusters.push({ items: ordered, stats: clusterStats(ordered) });
    }
    clusters.sort((a, b) => cmpStats(a.stats, b.stats));
    return clusters.flatMap(c => c.items);
  }

  function bandUrgency(pid, bandNodes, pr) {
    const s = bandNodes.length
      ? clusterStats(bandNodes)
      : { tier: 5, laneRank: 9, due: Infinity, minId: pid || '' };
    if (pr && pr.state === 'working' && s.tier > 1) s.tier = 1;
    if (pr && (pr.state === 'approval' || pr.state === 'input') && s.tier > 0) s.tier = 0;
    s.minId = pid || '~';
    return s;
  }

  function renderCard(node, onSelect) {
    const isMoving = node.lane === 'build' || node.lane === 'plan' || (node.lane === 'review' && node.mark !== 'Needs you');
    const cls = 'fn-card'
      + (node.mark === 'Needs you' ? ' is-needs' : node.lane === 'done' ? ' is-done' : isMoving ? ' is-moving' : '');
    const card = el('button', cls);
    card.type = 'button';
    card.dataset.nodeId = String(node.id || '');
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

    const rawBandIds = [...new Set([
      ...projects.map(p => p.id),
      ...nodes.map(n => n.project || ''),
    ])];
    const bandNodesMap = new Map(rawBandIds.map(pid => [
      pid,
      orderBandNodes(nodes.filter(n => (n.project || '') === pid)),
    ]));
    const bandIds = [...rawBandIds].sort((a, b) => {
      if (!a && b) return 1;
      if (a && !b) return -1;
      return cmpStats(
        bandUrgency(a, bandNodesMap.get(a) || [], projRooms.get(a)),
        bandUrgency(b, bandNodesMap.get(b) || [], projRooms.get(b)),
      );
    });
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

      const bandNodes = bandNodesMap.get(pid) || [];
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

  return { LANES, nodeUrgency, orderBandNodes, render };
})();
