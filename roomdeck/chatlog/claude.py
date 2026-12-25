"""Reads Claude Code's projects/<slug>/<session-id>.jsonl into chat events."""

import json
import re

from . import ARG_MAX, RESULT_MAX, TEXT_MAX, attach_action_meta, build_ask_history_event, clip, context_usage_dict, extract_pending_action, images_from_text, summary_from_dict

TASK_NOTIFICATION_RE = re.compile(r"\A\s*<task-notification\b")
INTERRUPTED_RE = re.compile(r"\[Request interrupted by user\b")
LOCAL_CMD_STDOUT_RE = re.compile(r"<local-command-stdout>(.*?)</local-command-stdout>", re.S)
BASH_INPUT_RE = re.compile(r"\A\s*<bash-input>(.*?)</bash-input>\s*\Z", re.S)
BASH_STDOUT_RE = re.compile(r"<bash-stdout>(.*?)</bash-stdout>", re.S)
BASH_STDERR_RE = re.compile(r"<bash-stderr>(.*?)</bash-stderr>", re.S)
SUMMARY_KEYS = ("description", "command", "file_path", "path", "pattern", "query", "url", "prompt")


def _extract_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text" and isinstance(item.get("text"), str):
                parts.append(item["text"])
            elif isinstance(item, str):
                parts.append(item)
        return "\n".join(parts)
    return ""


class Parser:
    def __init__(self):
        self.pending = {}
        self.pending_asks = {}
        self.pending_action = None
        self.last_assistant_text = ""
        self.open_turn = False
        self.model = ""
        self.effort = ""
        self.permission_mode = ""
        self.picker_seq = 0
        self.context_usage = None
        self._bash_seq = 0
        self._active_bash_id = None

    def feed(self, record):
        if not isinstance(record, dict):
            return []
        if record.get("isSidechain"):
            return []
        kind = record.get("type")
        at = record.get("timestamp") if isinstance(record.get("timestamp"), str) else ""
        base = {"at": at}
        if kind == "user":
            msg = record.get("message")
            raw_content = _extract_text(msg.get("content") if isinstance(msg, dict) else None)
            if LOCAL_CMD_STDOUT_RE.search(raw_content):
                self.picker_seq += 1
                self.open_turn = False
                self.pending_action = None
                return [dict(base, kind="picker_done", seq=self.picker_seq)]
        if record.get("isMeta"):
            return []
        if kind == "user" and (record.get("isCompactSummary") or record.get("isVisibleInTranscriptOnly")):
            return []
        if kind in ("queue-operation", "queued_command"):
            op = record.get("operation")
            if kind == "queued_command" or op == "enqueue":
                qtext = _extract_text(record.get("content") or record.get("command") or record.get("text") or "").strip()
                if qtext and not TASK_NOTIFICATION_RE.match(qtext):
                    return [dict(base, kind="queued", text=clip(qtext, TEXT_MAX)[0])]
            return []
        if kind == "user":
            return self._user(record, base)
        if kind == "assistant":
            return self._assistant(record, base)
        if kind == "system":
            return self._system(record, base)
        return []

    def _user(self, record, base):
        perm = record.get("permissionMode")
        if isinstance(perm, str) and perm:
            self.permission_mode = perm
        msg = record.get("message")
        content = msg.get("content") if isinstance(msg, dict) else None
        if content is None:
            return []
        events = []
        if isinstance(content, list):
            text_parts = []
            for block in content:
                if not isinstance(block, dict):
                    continue
                btype = block.get("type")
                if btype == "tool_result":
                    events.append(self._tool_result(block, base))
                elif btype == "text" and isinstance(block.get("text"), str):
                    text_parts.append(block["text"])
            raw_text = "\n".join(text_parts).strip()
        else:
            raw_text = _extract_text(content).strip()
        if not raw_text or TASK_NOTIFICATION_RE.match(raw_text):
            return events
        if INTERRUPTED_RE.search(raw_text):
            self.open_turn = False
            self.pending_asks.clear()
            self.pending_action = None
            self.last_assistant_text = ""
            events.append(dict(base, kind="status", status="interrupted", text="Interrupted"))
            return events
        bash_in = BASH_INPUT_RE.match(raw_text)
        if bash_in:
            cmd = bash_in.group(1).strip()
            self._bash_seq += 1
            call_id = f"bash-{self._bash_seq}"
            self._active_bash_id = call_id
            self.open_turn = False
            self.pending_asks.clear()
            self.pending_action = None
            self.last_assistant_text = ""
            events.append(dict(base, kind="user", text=f"!{cmd}" if cmd else "!"))
            events.append(dict(
                base, kind="tool", id=call_id, name="!",
                summary=clip(cmd, 160)[0], args={"command": clip(cmd, ARG_MAX)[0]},
            ))
            return events
        if BASH_STDOUT_RE.search(raw_text) or BASH_STDERR_RE.search(raw_text):
            m_out = BASH_STDOUT_RE.search(raw_text)
            m_err = BASH_STDERR_RE.search(raw_text)
            stdout = (m_out.group(1) if m_out else "").strip()
            stderr = (m_err.group(1) if m_err else "").strip()
            combined = f"{stdout}\n[stderr]\n{stderr}" if (stdout and stderr) else (stdout or stderr)
            text, cut = clip(combined, RESULT_MAX)
            status = "error" if stderr and not stdout else "ok"
            call_id = self._active_bash_id
            self._active_bash_id = None
            self.open_turn = False
            events.append(dict(base, kind="result", id=call_id, name="!", status=status, text=text, truncated=cut, exit=None))
            return events
        self.open_turn = True
        self.pending_asks.clear()
        self.pending_action = None
        self.last_assistant_text = ""
        text = clip(raw_text, TEXT_MAX)[0]
        events.append(dict(base, kind="user", text=text))
        events.extend(images_from_text(base, text))
        return events

    def _tool_result(self, block, base):
        call_id = str(block.get("tool_use_id") or "")
        name = self.pending.pop(call_id, "")
        if self.pending_action and (not call_id or self.pending_action.get("id") == call_id or self.pending_action.get("name") == name):
            self.pending_action = None
        raw = _extract_text(block.get("content"))
        text, cut = clip(raw.strip(), RESULT_MAX)
        status = "error" if block.get("is_error") else "ok"
        ask_action = self.pending_asks.pop(call_id, None) if call_id else None
        if ask_action:
            return build_ask_history_event(ask_action, text, status=status, base=base)
        return dict(base, kind="result", id=call_id or None, name=name, status=status, text=text, truncated=cut, exit=None)

    def _assistant(self, record, base):
        msg = record.get("message")
        if not isinstance(msg, dict):
            return []
        model = str(msg.get("model") or "")
        if model:
            self.model = model
        effort = msg.get("effort") or record.get("effort")
        if isinstance(effort, str) and effort:
            self.effort = effort
        usage = msg.get("usage")
        if isinstance(usage, dict):
            used = sum(int(usage.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
            window = 1_000_000 if "[1m]" in self.model.lower() else 200_000
            if used > 0:
                self.context_usage = context_usage_dict(used, window, approx=False)
        content = msg.get("content")
        if isinstance(content, str):
            content = [{"type": "text", "text": content}]
        if not isinstance(content, list):
            return []
        events = []
        for block in content:
            if not isinstance(block, dict):
                continue
            btype = block.get("type")
            if btype == "thinking":
                thinking = block.get("thinking")
                if isinstance(thinking, str) and thinking.strip():
                    events.append(dict(base, kind="thinking", text=clip(thinking.strip(), TEXT_MAX)[0]))
            elif btype == "text":
                raw = block.get("text")
                if isinstance(raw, str) and raw.strip():
                    text = clip(raw.strip(), TEXT_MAX)[0]
                    self.last_assistant_text = text
                    events.append(dict(base, kind="assistant", text=text, model=model))
                    events.extend(images_from_text(base, text))
            elif btype == "tool_use":
                call_id = str(block.get("id") or "")
                name = str(block.get("name") or "tool")[:80]
                raw_args = block.get("input") if isinstance(block.get("input"), dict) else {}
                shown = {str(k)[:60]: clip(v, ARG_MAX)[0] if isinstance(v, str) else v for k, v in raw_args.items()}
                if call_id:
                    self.pending[call_id] = name
                action = extract_pending_action(call_id, name, raw_args)
                if action:
                    self.pending_action = attach_action_meta(action, at=base.get("at") or "", context=self.last_assistant_text)
                    if action.get("kind") == "question":
                        if call_id:
                            self.pending_asks[call_id] = action
                        self.open_turn = True
                        continue
                self.open_turn = True
                events.append(dict(
                    base, kind="tool", id=call_id or None, name=name,
                    summary=summary_from_dict(raw_args, SUMMARY_KEYS),
                    args=json.loads(json.dumps(shown, ensure_ascii=False, default=str)),
                ))
        return events

    def _system(self, record, base):
        subtype = record.get("subtype")
        if subtype == "turn_duration":
            self.open_turn = False
            self.pending_action = None
            return []
        if subtype == "compact_boundary":
            meta = record.get("compactMetadata")
            trigger = meta.get("trigger") if isinstance(meta, dict) else ""
            if trigger == "auto" and self.open_turn:
                return [dict(base, kind="status", status="compacted")]
            self.open_turn = False
            self.pending_action = None
            return [dict(base, kind="status", status="compacted")]
        if subtype == "compacting":
            self.open_turn = False
            self.pending_action = None
            return [dict(base, kind="status", status="compacted")]
        if subtype == "informational" and record.get("tag") == "compacted_while_away":
            self.open_turn = False
            self.pending_action = None
            return []
        if subtype == "api_error":
            text = clip(str(record.get("content") or record.get("error") or ""), RESULT_MAX)[0]
            self.open_turn = False
            self.pending_action = None
            return [dict(base, kind="status", status="error", text=text)]
        return []


def parse_lines(lines):
    parser = Parser()
    out = []
    for line in lines:
        try:
            out.extend(parser.feed(json.loads(line)))
        except ValueError:
            continue
    return out
