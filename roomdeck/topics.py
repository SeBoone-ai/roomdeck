"""Generic topic receipts, PASS/PEND routing, and conductor status card."""

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import NamedTemporaryFile
import time
import uuid

from . import ask_store, conductor_notices, room

FIELDS = {"pass": ("WHY", "CTX", "OUT", "DONE"), "pend": ("TITLE", "CTX", "MILESTONE", "NEXT")}
SECTIONS = ("Active", "Waiting", "Pending")
PROPOSAL_KEY_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}")


def folder():
    return room.state_dir() / "topics"


@contextmanager
def locked(name):
    root = folder()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (root / (name + ".lock")).open("a", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf8", delete=False) as stream:
        try:
            stream.write(value)
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(stream.name, path)
            directory = os.open(path.parent, os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            Path(stream.name).unlink(missing_ok=True)


def read_json(path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return default


def record(key):
    if not re.fullmatch(r"t-[0-9a-f]{32}", key or ""):
        return None
    return read_json(folder() / f"{key}.json")


def save(ticket):
    atomic(folder() / f"{ticket['id']}.json", json.dumps(ticket, ensure_ascii=False))


def card():
    text = (room.state_dir() / "status.md").read_text(encoding="utf-8") if (room.state_dir() / "status.md").exists() else ""
    parts = {name: [] for name in SECTIONS}
    current = None
    for line in text.splitlines():
        if line.startswith("## ") and line[3:].strip() in parts:
            current = line[3:].strip()
        elif current and line.strip():
            parts[current].append(line.strip())
    return tuple("\n".join(parts[name]) or "none" for name in SECTIONS)


def publish(active=None, asks=None, pending=None):
    current = card()
    values = [v if v is not None else old for v, old in zip((active, asks, pending), current)]
    values = [v.strip() if isinstance(v, str) and v.strip() else "none" for v in values]
    body = "".join(f"## {name}\n{value}\n\n" for name, value in zip(SECTIONS, values))
    atomic(room.state_dir() / "status.md", body)
    return body


def generation():
    with locked("generation"):
        value = int(read_json(folder() / "generation", 0)) + 1
        atomic(folder() / "generation", str(value))
        return value


def start(action, ref, gen, source):
    if action not in FIELDS:
        raise ValueError(f"unknown action: {action}")
    key = f"t-{uuid.uuid4().hex}"
    ticket = {"id": key, "action": action, "state": "draft", "ref": ref,
              "generation": gen, "source": source, "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    save(ticket)
    atomic(folder() / "current", json.dumps(key))
    return ticket


def message(ticket):
    path = folder() / f"{ticket['id']}.msg"
    if not path.exists():
        return None
    raw = path.read_text(encoding="utf8")
    if len(raw.encode("utf8")) > 8000:
        raise ValueError("message too long")
    fields = {}
    for line in raw.splitlines():
        name, sep, value = line.partition(":")
        if not sep or not value.strip() or name in fields:
            raise ValueError("invalid message format")
        fields[name] = value.strip()
    if set(fields) != set(FIELDS[ticket["action"]]):
        raise ValueError("missing required message fields")
    return fields


def receive_message(ticket):
    fields = message(ticket)
    if fields is None:
        return False
    ticket.update(body=fields, state="receipt")
    save(ticket)
    return True


def main_source():
    identity = room.tmux("display-message", "-p", "-t", "=main:", "#{pane_id}:#{pane_pid}:#{@roomdeck_agent_started}")
    if identity.returncode or not identity.stdout.strip():
        return ""
    return hashlib.sha256(identity.stdout.encode()).hexdigest()


def _parse_direct_pass_fields(why=None, ctx=None, out=None, done=None, file_path=None):
    if file_path:
        if any(v is not None for v in (why, ctx, out, done)):
            raise ValueError("--file cannot be combined with --why/--ctx/--out/--done")
        raw_text = Path(file_path).read_text(encoding="utf8")
        if len(raw_text.encode("utf8")) > 8000:
            raise ValueError("message too long")
        raw_fields = {}
        for line in raw_text.splitlines():
            k, sep, v = line.partition(":")
            if not sep or not v.strip() or k in raw_fields:
                raise ValueError("invalid message format")
            raw_fields[k] = v.strip()
        if set(raw_fields) != set(FIELDS["pass"]):
            raise ValueError("missing required message fields")
    else:
        raw_fields = {"WHY": why, "CTX": ctx, "OUT": out, "DONE": done}
    fields = {}
    for k in FIELDS["pass"]:
        cleaned = " ".join(str(raw_fields.get(k) or "").split())
        if not cleaned:
            raise ValueError(f"{k} is required")
        fields[k] = cleaned
    msg_text = "\n".join(f"{k}: {v}" for k, v in fields.items()) + "\n"
    if len(msg_text.encode("utf8")) > 8000:
        raise ValueError("message too long")
    return fields, msg_text


def _deliver_line(target_room, line):
    if not room.is_ready_for_input(target_room):
        return False
    send = room.tmux("send-keys", "-t", f"={target_room}:", "-l", "--", line)
    if send.returncode != 0:
        return False
    time.sleep(0.05)
    enter = room.tmux("send-keys", "-t", f"={target_room}:", "Enter")
    return enter.returncode == 0


def outbox_path():
    return folder() / "outbox.json"


def read_outbox():
    data = read_json(outbox_path(), [])
    return [r for r in data if isinstance(r, dict) and r.get("id")] if isinstance(data, list) else []


def _save_outbox(items):
    atomic(outbox_path(), json.dumps(items, ensure_ascii=False, indent=2))


def enqueue_outbox(entry_id, target_room, line, *, session_ref="", ts=None):
    """Idempotently append a message to the persistent delivery outbox."""
    if not entry_id or not target_room or not line:
        raise ValueError("outbox entry requires id, target_room, and line")
    with locked("outbox"):
        items = read_outbox()
        if any(it.get("id") == entry_id for it in items):
            return False
        items.append({
            "id": str(entry_id),
            "target": str(target_room),
            "session_ref": str(session_ref or ""),
            "line": str(line),
            "ts": time.time() if ts is None else float(ts),
        })
        _save_outbox(items)
        return True


def _parse_iso_ts(raw):
    if isinstance(raw, (int, float)):
        return float(raw)
    if not isinstance(raw, str) or not raw.strip():
        return None
    from datetime import datetime, timezone
    try:
        dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def _room_exists(name):
    return bool(room.is_room(name) and room.tmux("has-session", "-t", f"={name}").returncode == 0)


def _room_created_epoch(name):
    for row in room.sessions():
        if row.get("name") == name:
            try:
                return float(row.get("created") or 0)
            except (TypeError, ValueError):
                return None
    return None


def resolve_ask_target(item, *, fallback_order=(room.CONDUCTOR, room.MAIN)):
    """Return (target_room, original_closed) without routing into a reused room."""
    owner = str(item.get("room") or item.get("from") or room.CONDUCTOR).strip()
    expected_ref = str(item.get("session_ref") or "").strip()
    if owner and _room_exists(owner):
        if expected_ref:
            if room.session_ref(owner) == expected_ref:
                return owner, False
        else:
            card_ts = _parse_iso_ts(item.get("created_at") or item.get("ts"))
            room_ts = _room_created_epoch(owner)
            if card_ts is None or room_ts is None or room_ts <= card_ts:
                return owner, False
    for cand in fallback_order:
        if cand != owner and _room_exists(cand):
            return cand, True
    if fallback_order:
        return fallback_order[0], True
    return room.CONDUCTOR, True


def flush_outbox(deliver_fn=None, *, only_id=None, only_target=None):
    """Deliver queued outbox entries in per-room order; drop each only on success."""
    send = deliver_fn or _deliver_line
    sent_ids = []
    blocked_targets = set()
    with locked("outbox"):
        items = read_outbox()
        if not items:
            return {"status": "empty", "sent": []}
        remaining = []
        changed = False
        for it in items:
            eid = str(it.get("id") or "")
            target = str(it.get("target") or "")
            line = str(it.get("line") or "")
            if (only_id and eid != only_id) or (only_target and target != only_target):
                remaining.append(it)
                continue
            if target in blocked_targets:
                remaining.append(it)
                continue
            expected_ref = str(it.get("session_ref") or "").strip()
            if room.is_project_room(target):
                from . import project_rooms
                pid = room.project_id_from_room(target)
                project_rooms.enqueue_inbox(pid, f"outbox-{eid}", "message", {"line": line})
                project_rooms.wake(pid, reason="outbox")
                sent_ids.append(eid)
                changed = True
                continue
            if expected_ref and _room_exists(target) and room.session_ref(target) != expected_ref:
                fallback = room.CONDUCTOR if _room_exists(room.CONDUCTOR) else room.MAIN
                target = fallback if fallback != target else room.MAIN
                line = f"{line} (original room closed)" if "(original room closed)" not in line else line
            if send(target, line):
                sent_ids.append(eid)
                changed = True
            else:
                blocked_targets.add(str(it.get("target") or ""))
                remaining.append(it)
        if changed:
            _save_outbox(remaining)
    return {"status": "sent" if sent_ids else "waiting", "sent": sent_ids, "remaining": len(remaining)}


def format_pass_line(ticket, msg_path, *, sender="main"):
    """Single PASS formatter shared by initial delivery and retries."""
    tid = str(ticket.get("id") or "")
    pid = str(ticket.get("project") or "").strip()
    if pid and room.PROJECT_ID_RE.fullmatch(pid):
        return f"[{sender}->conductor] PASS {tid} project={pid} read {msg_path}"
    return f"[{sender}->conductor] PASS {tid} read {msg_path}"


def direct_pass(why=None, ctx=None, out=None, done=None, *, file_path=None, ref=None, source=None, deliver=None, project=None, board_task=None):
    _, msg_text = _parse_direct_pass_fields(why=why, ctx=ctx, out=out, done=done, file_path=file_path)
    proj = str(project or "").strip()
    if proj and not room.PROJECT_ID_RE.fullmatch(proj):
        raise ValueError(f"invalid project id: {proj!r}")
    btask = str(board_task or "").strip()
    with locked("operations"):
        main_ref = ref or room.session_ref("main") or "main"
        src = source or main_source()
        ticket = start("pass", main_ref, generation(), src)
        if proj:
            ticket["project"] = proj
        if btask:
            ticket["board_task"] = btask
        key = ticket["id"]
        msg_path = folder() / f"{key}.msg"
        atomic(msg_path, msg_text)
        if not receive_message(ticket):
            raise ValueError("invalid message format")
        line = format_pass_line(ticket, msg_path, sender="main")
        if deliver is None:
            sent = _deliver_line("conductor", line)
        else:
            sent = bool(deliver("conductor", line))
        if sent:
            ticket["called"] = time.time()
            save(ticket)
    return {"id": key, "state": "receipt", "sent": sent, "msg": str(msg_path)}


def accept(key):
    with locked("operations"):
        ticket = record(key)
        if ticket and ticket["action"] == "pend" and ticket["state"] == "draft":
            if ticket["generation"] != generation() or ticket["id"] != read_json(folder() / "current"):
                raise ValueError("topic superseded")
            receive_message(ticket)
        if not ticket or ticket["state"] not in ("receipt", "ready", "guide", "done"):
            raise ValueError("invalid ticket id")
        if ticket.get("ack"):
            return ticket["ack"]
        fields = ticket["body"]
        active, _, pending = card()
        if ticket["action"] == "pend":
            receipt = "pending"
            if key not in pending:
                line = f"{fields['TITLE']} ({key})"
                publish(pending=line if pending == "none" else line + "\n" + pending)
        else:
            receipt = "accepted"
            if key not in active:
                line = f"conductor {fields['OUT']} ({key})"
                publish(active=line if active == "none" else line + "\n" + active)
        ticket.update(state="ready", ack=f"ACK {key} {receipt}")
        save(ticket)
        return ticket["ack"]


def route(key, output, owner, after=None, **meta):
    if owner not in room.WORK or not key or not output or key == after:
        raise ValueError("invalid work reservation")
    with locked("traffic"):
        path = folder() / "traffic"
        jobs = read_json(path, {})
        if after and after not in jobs:
            raise ValueError(f"missing prior task: {after}")
        if key in jobs and jobs[key].get("room") != owner:
            prev = jobs[key]
            if not (isinstance(prev, dict) and (prev.get("released") or prev.get("state") == "hold")):
                raise ValueError("task already routed")
        for other_key, job in jobs.items():
            if other_key != key and job.get("room") == owner and not job.get("released"):
                raise ValueError("room already assigned")
        entry = {"output": output, "room": owner, "after": after,
                 "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        prev = jobs.get(key)
        if isinstance(prev, dict) and prev.get("handover_path"):
            entry["prior_handover_path"] = prev["handover_path"]
        for carry_key in ("board_task", "project", "ticket", "lane"):
            if isinstance(prev, dict) and prev.get(carry_key) and meta.get(carry_key) is None:
                entry[carry_key] = prev[carry_key]
        if meta.get("lane") is not None:
            lane_val = str(meta["lane"]).strip().lower()
            if lane_val not in ("plan", "build", "review"):
                raise ValueError(f"invalid lane: {meta['lane']}")
            meta["lane"] = lane_val
        for mk, mv in meta.items():
            if mv is not None:
                entry[mk] = mv
        jobs[key] = entry
        atomic(path, json.dumps(jobs, ensure_ascii=False))
    refresh_card()
    return key, owner


def hold_job(key, handover_path, ts=None):
    """Mark an active job as held (sleeping) with its handover path under the traffic lock."""
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts if ts is not None else time.time()))
    with locked("traffic"):
        path = folder() / "traffic"
        jobs = read_json(path, {})
        if not isinstance(jobs, dict) or key not in jobs or not isinstance(jobs[key], dict):
            return False
        jobs[key]["state"] = "hold"
        jobs[key]["released"] = stamp
        jobs[key]["handover_path"] = str(handover_path)
        jobs[key]["held_at"] = stamp
        atomic(path, json.dumps(jobs, ensure_ascii=False))
    refresh_card()
    return True


def _ticket_is_closed(ticket, jobs):
    if ticket.get("state") == "done":
        return True
    if ticket.get("project"):
        return False
    tid = str(ticket.get("id") or "")
    linked = [
        jv for jk, jv in jobs.items()
        if isinstance(jv, dict) and (jk == tid or jv.get("ticket") == tid)
    ]
    if not linked:
        return False
    return all(bool(j.get("released")) and j.get("state") != "hold" for j in linked)


def _ticket_owner_label(ticket):
    pid = str(ticket.get("project") or "").strip()
    if pid and room.PROJECT_ID_RE.fullmatch(pid):
        try:
            from . import project_rooms
            return project_rooms._project_name(pid)
        except Exception:  # noqa: BLE001
            return pid
    return "conductor"


def release(target_room, key):
    with locked("traffic"):
        path = folder() / "traffic"
        jobs = read_json(path, {})
        if key not in jobs or jobs[key].get("room") != target_room:
            raise ValueError("task not routed to room")
        jobs[key]["released"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        atomic(path, json.dumps(jobs, ensure_ascii=False))
    with locked("operations"):
        jobs_now = read_json(folder() / "traffic", {})
        job = jobs_now.get(key) if isinstance(jobs_now, dict) else None
        cand_tid = str((job or {}).get("ticket") or key)
        ticket = record(cand_tid)
        if ticket and not ticket.get("project") and ticket.get("action") == "pass" and ticket.get("state") != "done":
            if _ticket_is_closed(ticket, jobs_now):
                ticket["state"] = "done"
                ticket["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                save(ticket)
    refresh_card()


def refresh_card():
    with locked("operations"):
        jobs = read_json(folder() / "traffic", {})
        active_lines = []
        seen_tasks = set()
        for jtask, job in jobs.items():
            if not isinstance(job, dict):
                continue
            if job.get("state") == "hold":
                seen_tasks.add(jtask)
                jlabel = str(job.get("label") or job.get("output") or jtask).strip()
                hpath = str(job.get("handover_path") or "").strip()
                suffix = f" handover={hpath}" if hpath else ""
                active_lines.append(f"hold {jlabel} ({jtask}){suffix}")
                continue
            if job.get("released"):
                continue
            jroom = str(job.get("room") or "queued").strip()
            seen_tasks.add(jtask)
            jlabel = str(job.get("label") or job.get("output") or jtask).strip()
            active_lines.append(f"{jroom} {jlabel} ({jtask})")
        for p in sorted(folder().glob("t-*.json")):
            ticket = read_json(p)
            if not isinstance(ticket, dict) or ticket.get("action") != "pass" or ticket.get("state") != "ready":
                continue
            if _ticket_is_closed(ticket, jobs):
                continue
            tid = ticket.get("id", "")
            if tid in seen_tasks:
                continue
            out_label = (ticket.get("body") or {}).get("OUT") or tid
            owner_label = _ticket_owner_label(ticket)
            active_lines.append(f"{owner_label} {out_label} ({tid})")
        active_text = "\n".join(active_lines) if active_lines else "none"

        asks = ask_store.read_raw_asks()
        ask_lines = []
        for a in asks:
            if not isinstance(a, dict) or ask_store.kind_of(a) in ("proposal", "notice"):
                continue
            aid = a.get("id", "?")
            case_name = str(a.get("case") or a.get("room") or "?").strip()
            body_text = " ".join(str(a.get("text") or a.get("question") or "").split())
            ask_lines.append(f"- {aid} ({case_name}) {body_text}" if body_text else f"- {aid} ({case_name})")
        asks_text = "\n".join(ask_lines) if ask_lines else "none"
        publish(active_text, asks_text)


def save_proposal(report_id, source_path, *, submit=True):
    """Store a done report's next-step proposal or notice and optionally queue it into Remind."""
    if not PROPOSAL_KEY_RE.fullmatch(report_id or ""):
        raise ValueError("invalid report id")
    data = json.loads(Path(source_path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not str(data.get("conclusion") or "").strip():
        raise ValueError("proposal JSON requires non-empty conclusion")
    is_notice = str(data.get("next_action") or "").strip().lower() == "none"
    if not is_notice and (
        not str(data.get("recommend_title") or "").strip() or not str(data.get("recommend_brief") or "").strip()
    ):
        raise ValueError("proposal JSON requires recommend_title and recommend_brief")
    out_dir = folder() / "proposals"
    out_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    payload = dict(data, report_id=report_id, saved_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    atomic(out_dir / f"{report_id}.json", json.dumps(payload, ensure_ascii=False, indent=2))
    if submit:
        entry = {
            "text": str(data["conclusion"]).strip(),
            "case": str(data.get("case") or report_id).strip(),
            "from": str(data.get("from") or "conductor").strip(),
            "room": str(data.get("room") or "conductor").strip(),
            "source_task_id": report_id,
            "dedup_key": str(data.get("dedup_key") or report_id).strip(),
        }
        for key in ("detail", "artifact", "artifact_label"):
            val = str(data.get(key) or "").strip()
            if val:
                entry[key] = val
        if is_notice:
            ask_store.submit_notice(entry)
        else:
            entry["recommend"] = str(data["recommend_title"]).strip()
            entry["recommend_brief"] = str(data["recommend_brief"]).strip()
            alt = str(data.get("alt_label") or "").strip()
            if alt:
                entry["alt_label"] = alt
            ask_store.submit_proposal(entry)


def save_no_proposal_reason(report_id, reason, summary=""):
    if not PROPOSAL_KEY_RE.fullmatch(report_id or ""):
        raise ValueError("invalid report id")
    cleaned = " ".join(str(reason or "").split()).strip()
    if not cleaned:
        raise ValueError("no-proposal-reason must be non-empty")
    out_dir = folder() / "proposals"
    out_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    payload = {
        "report_id": report_id,
        "no_proposal_reason": cleaned,
        "summary": str(summary or ""),
        "saved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    atomic(out_dir / f"{report_id}.skip.json", json.dumps(payload, ensure_ascii=False, indent=2))


def resolve_resume_dir(candidate_dir, *, fallback=None):
    """Return a usable directory to resume work when a worktree path is gone.

    Checks candidate_dir directly, then asks git for the common repo dir if an ancestor
    remains inside a repository. Uses no hardcoded personal repository lists.
    """
    if candidate_dir:
        path = Path(candidate_dir).expanduser()
        if path.is_dir():
            return str(path)
        for parent in path.parents:
            if not parent.is_dir():
                continue
            try:
                res = subprocess.run(
                    ["git", "-C", str(parent), "rev-parse", "--git-common-dir"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
            except (OSError, subprocess.SubprocessError):
                break
            if res.returncode == 0:
                common = Path(res.stdout.strip())
                if not common.is_absolute():
                    common = (parent / common).resolve()
                repo_root = common.parent if common.name == ".git" else common
                if repo_root.is_dir():
                    return str(repo_root)
            break
    if fallback and Path(fallback).expanduser().is_dir():
        return str(Path(fallback).expanduser())
    return str(Path.home())


def _active_jobs_for_room(target_room):
    jobs = read_json(folder() / "traffic", {})
    if not isinstance(jobs, dict):
        return []
    return [
        key for key, job in jobs.items()
        if isinstance(job, dict) and not job.get("released") and job.get("room") == target_room
    ]


def record_report(source_room, kind, key, summary):
    """Persist a worker ACK/RPT/RELEASE report and forward to conductor if open."""
    room.check_session(source_room)
    if kind == "RPT":
        active_keys = _active_jobs_for_room(source_room)
        if active_keys and key not in active_keys:
            allowed_review = key.startswith(("rev-", "consult-")) and any(
                key.startswith(f"rev-{ak}") or key.startswith(f"consult-{ak}") for ak in active_keys
            )
            if not allowed_review:
                raise ValueError(f"report key {key!r} does not match active job for {source_room}: {active_keys}")
    reports_dir = folder() / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    entry = {
        "room": source_room,
        "kind": kind,
        "key": key,
        "summary": summary,
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    atomic(reports_dir / f"{key}-{kind}.json", json.dumps(entry, ensure_ascii=False, indent=2))
    jobs = read_json(folder() / "traffic", {})
    job = jobs.get(key) if isinstance(jobs, dict) else None
    if not isinstance(job, dict) and key.startswith(("rev-", "consult-")):
        for jk in _active_jobs_for_room(source_room):
            if key.startswith(f"rev-{jk}") or key.startswith(f"consult-{jk}"):
                job = jobs.get(jk)
                break
    pid = str((job or {}).get("project") or "").strip()
    routed_to_project = False
    if pid and room.PROJECT_ID_RE.fullmatch(pid):
        try:
            from . import project_rooms
            if project_rooms.is_enabled():
                item_hash = hashlib.sha256(f"{key}:{kind}:{summary}:{entry['ts']}".encode("utf-8")).hexdigest()[:12]
                project_rooms.enqueue_inbox(
                    pid,
                    f"rpt-{key}-{kind}-{item_hash}",
                    "report",
                    {"room": source_room, "kind": kind, "key": key, "summary": summary, "ts": entry["ts"]},
                )
                if kind == "RPT":
                    project_rooms.wake(pid, reason=f"report:{key}")
                routed_to_project = True
        except Exception:  # noqa: BLE001
            routed_to_project = False

    send_to_conductor = True
    if routed_to_project:
        try:
            from . import conductor_step
            if conductor_step.is_enabled():
                send_to_conductor = False
        except Exception:  # noqa: BLE001
            pass

    if send_to_conductor:
        conductor_notices.enqueue_or_deliver(
            source_room,
            kind,
            key,
            summary,
            deliver_fn=lambda line: _deliver_line("conductor", line),
        )
    return entry


def settle_proposal(proposal_id, ticket_id):
    ask_store.drop_ask(proposal_id)
    ask_store.append_proposal_decision({
        "id": proposal_id,
        "decision": "approve_rec",
        "ticket_id": ticket_id,
        "decided_at": ask_store.now_iso(),
    })


def tickets():
    items = []
    for path in folder().glob("t-*.json"):
        data = read_json(path)
        if data:
            items.append(data)
    return sorted(items, key=lambda item: item.get("created", ""))


def overview():
    """Return a snapshot of active jobs, held jobs, open tickets, reports, asks, and rooms."""
    jobs = read_json(folder() / "traffic", {})
    active_jobs = {k: v for k, v in jobs.items() if isinstance(v, dict) and not v.get("released")}
    held_jobs = {k: v for k, v in jobs.items() if isinstance(v, dict) and v.get("state") == "hold"}
    reports = []
    reports_dir = folder() / "reports"
    if reports_dir.is_dir():
        for path in sorted(reports_dir.glob("*.json")):
            data = read_json(path)
            if isinstance(data, dict):
                reports.append(data)
    reports.sort(key=lambda r: r.get("ts", ""))
    raw_asks = [ask_store.normalize(a) for a in ask_store.read_raw_asks() if isinstance(a, dict)]
    asks = [a for a in raw_asks if a.get("kind") == "ask"]
    proposals = [a for a in raw_asks if a.get("kind") == "proposal"]
    notices = [a for a in raw_asks if a.get("kind") == "notice"]
    try:
        open_rooms = [r for r in room.sessions() if r.get("room")]
    except (OSError, room.RoomError):
        open_rooms = []
    active, waiting, pending = card()
    return {
        "card": {"active": active, "waiting": waiting, "pending": pending},
        "active_jobs": active_jobs,
        "held_jobs": held_jobs,
        "open_tickets": [t for t in tickets() if t.get("state") in ("receipt", "ready")],
        "reports": reports,
        "asks": asks,
        "proposals": proposals,
        "notices": notices,
        "rooms": [{"name": r["name"], "label": r.get("label", ""), "cwd": r.get("cwd", "")} for r in open_rooms],
    }


def _format_overview(data):
    lines = ["## Active"]
    lines.append(data["card"]["active"])
    lines.append("\n## Rooms")
    if data["rooms"]:
        for r in data["rooms"]:
            label = f" ({r['label']})" if r["label"] else ""
            lines.append(f"- {r['name']}{label}: {r['cwd']}")
    else:
        lines.append("none")
    lines.append("\n## Remind")
    lines.append(f"asks={len(data['asks'])} proposals={len(data['proposals'])} notices={len(data.get('notices', []))}")
    lines.append("\n## Reports")
    if data["reports"]:
        for rep in data["reports"][-10:]:
            lines.append(f"- [{rep.get('room', '?')}] {rep.get('kind', '?')} {rep.get('key', '?')}: {rep.get('summary', '')}")
    else:
        lines.append("none")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="roomdeck.topics")
    sub = parser.add_subparsers(dest="cmd", required=True)

    route_cmd = sub.add_parser("route")
    route_cmd.add_argument("key")
    route_cmd.add_argument("output")
    route_cmd.add_argument("room")
    route_cmd.add_argument("--after")
    route_cmd.add_argument("--label")
    route_cmd.add_argument("--board-task")
    route_cmd.add_argument("--project")
    route_cmd.add_argument("--ticket")
    route_cmd.add_argument("--lane", choices=("plan", "build", "review"))

    release_cmd = sub.add_parser("release")
    release_cmd.add_argument("room")
    release_cmd.add_argument("key")

    report_cmd = sub.add_parser("report")
    report_cmd.add_argument("room")
    report_cmd.add_argument("kind", choices=("ACK", "RPT", "RELEASE"))
    report_cmd.add_argument("key")
    report_cmd.add_argument("summary")
    report_cmd.add_argument("--proposal-json")
    report_cmd.add_argument("--no-proposal-reason")

    dp_cmd = sub.add_parser("direct-pass")
    dp_cmd.add_argument("--why")
    dp_cmd.add_argument("--ctx")
    dp_cmd.add_argument("--out")
    dp_cmd.add_argument("--done")
    dp_cmd.add_argument("--file")
    dp_cmd.add_argument("--proposal-id")
    dp_cmd.add_argument("--project")
    dp_cmd.add_argument("--board-task")

    card_cmd = sub.add_parser("card")
    card_cmd.add_argument("--active")
    card_cmd.add_argument("--asks")
    card_cmd.add_argument("--pending")
    card_cmd.add_argument("--auto", action="store_true")

    acc_cmd = sub.add_parser("accept")
    acc_cmd.add_argument("id")

    sub.add_parser("tickets")

    ov_cmd = sub.add_parser("overview")
    ov_cmd.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    if args.cmd == "tickets":
        print(json.dumps(tickets(), ensure_ascii=False))
    elif args.cmd == "route":
        print(*route(
            args.key,
            args.output,
            args.room,
            args.after,
            label=args.label,
            board_task=args.board_task,
            project=args.project,
            ticket=args.ticket,
            lane=args.lane,
        ))
    elif args.cmd == "release":
        release(args.room, args.key)
    elif args.cmd == "report":
        if args.proposal_json and args.no_proposal_reason:
            parser.error("use either --proposal-json or --no-proposal-reason, not both")
        summary_head = str(args.summary or "").strip().split(None, 1)[0] if str(args.summary or "").strip() else ""
        is_done_rpt = args.kind == "RPT" and summary_head == "done"
        if is_done_rpt and not str(args.key or "").startswith(("rev-", "consult-")):
            if not args.proposal_json and not str(args.no_proposal_reason or "").strip():
                raise SystemExit("done RPT requires --proposal-json <file> or --no-proposal-reason <reason>")
        if args.proposal_json:
            save_proposal(args.key, args.proposal_json)
        elif args.no_proposal_reason:
            save_no_proposal_reason(args.key, args.no_proposal_reason, args.summary)
        record_report(args.room, args.kind, args.key, args.summary)
    elif args.cmd == "direct-pass":
        res = direct_pass(
            why=args.why,
            ctx=args.ctx,
            out=args.out,
            done=args.done,
            file_path=args.file,
            project=args.project,
            board_task=args.board_task,
        )
        status = "sent" if res["sent"] else "queued"
        print(f"PASS {res['id']} {status} {res['msg']}")
        if args.proposal_id:
            settle_proposal(args.proposal_id, res["id"])
    elif args.cmd == "card":
        if args.auto:
            refresh_card()
            return
        publish(args.active, args.asks, args.pending)
    elif args.cmd == "accept":
        print(accept(args.id))
    elif args.cmd == "overview":
        data = overview()
        print(json.dumps(data, ensure_ascii=False) if args.json else _format_overview(data))


if __name__ == "__main__":
    main()
