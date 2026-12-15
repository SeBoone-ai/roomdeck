"""Reads agy's brain/<conversation>/.system_generated/logs/transcript.jsonl into chat events.

The file is append-only, one step per line. A PLANNER_RESPONSE with N tool_calls is followed by
exactly N GENERIC lines holding their results, in order.
"""

import json
import re
from collections import deque

from . import ARG_MAX, RESULT_MAX, SUMMARY_MAX, TEXT_MAX, attach_action_meta, build_ask_history_event, clip, context_usage_dict, extract_pending_action, image_paths, images_from_text, summary_from_dict

IMAGE_TOOLS = {"generate_image", "view_file"}
USER_REQUEST_RE = re.compile(r"<USER_REQUEST>\n?(.*?)\n?</USER_REQUEST>", re.S)
META_BLOCK_RE = re.compile(r"<(ADDITIONAL_METADATA|USER_SETTINGS_CHANGE)>.*?</\1>", re.S)
STAMP_RE = re.compile(r"\A(?:(?:Created|Completed) At: [^\n]*\n)+")
STATUS = {"DONE": "ok", "ERROR": "error", "RUNNING": "running", "CANCELED": "error"}


def decode_arg(value):
    # agy stores most string arguments JSON-encoded a second time ('"3:4"').
    if isinstance(value, str) and len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        try:
            decoded = json.loads(value)
        except ValueError:
            return value
        return decoded if isinstance(decoded, str) else value
    return value


def tool_summary(name, args):
    return summary_from_dict(
        args, ("toolSummary", "CommandLine", "Path", "AbsolutePath", "TargetFile", "Query", "Url", "ImageName", "Prompt"))


def user_text(content):
    requests = USER_REQUEST_RE.findall(content or "")
    text = "\n".join(requests) if requests else META_BLOCK_RE.sub("", content or "")
    return text.strip()


class Parser:
    def __init__(self):
        self.pending = deque()
        self.pending_asks = {}
        self.pending_action = None
        self.last_assistant_text = ""
        self.model = ""
        self.effort = ""
        self.permission_mode = ""
        self.picker_seq = 0
        self.context_usage = None
        self.open_turn = False

    def feed(self, record):
        if not isinstance(record, dict):
            return []
        kind, source = record.get("type"), record.get("source")
        step = record.get("step_index")
        at = record.get("created_at") if isinstance(record.get("created_at"), str) else ""
        base = {"step": step if isinstance(step, int) else None, "at": at}
        if record.get("status") == "CANCELED":
            self.pending.clear()
            self.pending_asks.clear()
            self.pending_action = None
            self.open_turn = False
        if kind == "USER_INPUT":
            self.pending.clear()
            self.pending_asks.clear()
            self.pending_action = None
            self.last_assistant_text = ""
            text = clip(user_text(record.get("content")), TEXT_MAX)[0]
            if not text:
                return []
            self.open_turn = True
            return [dict(base, kind="user", text=text), *images_from_text(base, text)]
        if kind == "PLANNER_RESPONSE":
            return self._planner(record, base)
        if kind == "GENERIC" and source == "MODEL":
            return self._result(record, base)
        if kind == "CHECKPOINT":
            self.pending.clear()
            self.pending_asks.clear()
            self.pending_action = None
            return [dict(base, kind="status", status="compacted")]
        if kind == "ERROR_MESSAGE":
            self.open_turn = False
            self.pending_asks.clear()
            self.pending_action = None
            text = clip(str(record.get("content") or record.get("error") or ""), RESULT_MAX)[0]
            return [dict(base, kind="status", status="error", text=text)]
        return []

    def _planner(self, record, base):
        self.pending.clear()
        self.pending_asks.clear()
        self.pending_action = None
        model = str(record.get("model") or "")
        if model:
            self.model = model
            for lvl in ("xhigh", "high", "medium", "low", "max", "minimal"):
                if model.endswith(f"-{lvl}"):
                    self.effort = lvl
                    break
        effort = record.get("effort")
        if isinstance(effort, str) and effort:
            self.effort = effort
        if isinstance(record.get("input_tokens"), int):
            used = record["input_tokens"] + int(record.get("cache_read_tokens") or 0)
            window = 200_000 if "claude" in self.model.lower() else 1_000_000
            self.context_usage = context_usage_dict(used, window, approx=True)
        events = []
        thinking = record.get("thinking")
        if isinstance(thinking, str) and thinking.strip():
            events.append(dict(base, kind="thinking", text=clip(thinking.strip(), TEXT_MAX)[0]))
        content = record.get("content")
        if isinstance(content, str) and content.strip():
            text = clip(content.strip(), TEXT_MAX)[0]
            self.last_assistant_text = text
            events.append(dict(base, kind="assistant", text=text, model=str(record.get("model") or "")))
            events.extend(images_from_text(base, text))
        calls = record.get("tool_calls") or []
        for n, call in enumerate(calls):
            if not isinstance(call, dict):
                continue
            name = str(call.get("name") or "tool")[:80]
            raw = call.get("args") if isinstance(call.get("args"), dict) else {}
            args = {str(k)[:60]: decode_arg(v) for k, v in raw.items()}
            shown = {k: clip(v, ARG_MAX)[0] if isinstance(v, str) else v for k, v in args.items() if k != "toolSummary"}
            call_id = f"{base['step']}.{n}"
            self.pending.append((call_id, name))
            action = extract_pending_action(call_id, name, args)
            if action:
                self.pending_action = attach_action_meta(action, at=base.get("at") or "", context=self.last_assistant_text)
                if action.get("kind") == "question":
                    self.pending_asks[call_id] = action
                    continue
            events.append(dict(base, kind="tool", id=call_id, name=name, summary=tool_summary(name, args),
                               args=json.loads(json.dumps(shown, ensure_ascii=False, default=str))))
        if record.get("status") != "CANCELED":
            self.open_turn = bool(self.pending)
        return events

    def _result(self, record, base):
        call_id, name = self.pending.popleft() if self.pending else (None, "")
        if self.pending_action and (not call_id or self.pending_action.get("id") == call_id or self.pending_action.get("name") == name):
            self.pending_action = None
        body = STAMP_RE.sub("", str(record.get("content") or ""))
        error = record.get("error")
        if isinstance(error, str) and error and error not in body:
            body = f"{error}\n{body}" if body else error
        text, cut = clip(body.strip(), RESULT_MAX)
        exit_code = record.get("exit_code")
        status = STATUS.get(record.get("status"), "ok")
        if status == "ok" and exit_code not in (None, 0):
            status = "error"
        ask_action = self.pending_asks.pop(call_id, None) if call_id else None
        if ask_action:
            return [build_ask_history_event(ask_action, text, status=status, base=base)]
        event = dict(base, kind="result", id=call_id, name=name, status=status,
                     text=text, truncated=cut or bool(record.get("truncated_fields")),
                     exit=exit_code if isinstance(exit_code, int) else None)
        images = images_from_text(base, body) if name in IMAGE_TOOLS and event["status"] == "ok" else []
        return [event, *images]


def parse_lines(lines):
    parser = Parser()
    out = []
    for line in lines:
        try:
            out.extend(parser.feed(json.loads(line)))
        except ValueError:
            continue
    return out
