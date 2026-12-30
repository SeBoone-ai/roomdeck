"""Reads Codex CLI's sessions/YYYY/MM/DD/rollout-*.jsonl into chat events."""

import json
import re

from . import ARG_MAX, RESULT_MAX, TEXT_MAX, attach_action_meta, build_ask_history_event, clip, context_usage_dict, extract_pending_action, images_from_text, summary_from_dict

OAI_MEM_CITATION_RE = re.compile(r"\s*<oai-mem-citation>.*?</oai-mem-citation>\s*", re.S)
USER_SHELL_CMD_RE = re.compile(
    r"\A\s*<user_shell_command>\s*<command>\s*(.*?)\s*</command>\s*<result>\s*(.*?)\s*</result>\s*</user_shell_command>\s*\Z",
    re.S,
)
EXIT_CODE_RE = re.compile(r"^Exit code:\s*(-?\d+)\s*$", re.M)
OUTPUT_SECTION_RE = re.compile(r"(?:^|\n)Output:\n?(.*)\Z", re.S)
AGENTS_MD_INSTRUCTIONS_RE = re.compile(r"\A#\s*AGENTS\.md instructions\b", re.I)
SUMMARY_KEYS = ("command", "cmd", "path", "file_path", "query", "url", "prompt")


def _join_content(content):
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    parts = []
    for item in content:
        if isinstance(item, dict):
            text = item.get("text")
            if isinstance(text, str):
                parts.append(text)
    return "\n".join(parts)


class Parser:
    def __init__(self):
        self.pending = {}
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
        rtype = record.get("type")
        payload = record.get("payload") if isinstance(record.get("payload"), dict) else {}
        at = record.get("timestamp") if isinstance(record.get("timestamp"), str) else ""
        base = {"at": at}
        if rtype == "turn_context":
            model = payload.get("model")
            if isinstance(model, str) and model:
                self.model = model
            effort = payload.get("effort") or payload.get("reasoning_effort")
            if isinstance(effort, str) and effort:
                self.effort = effort
            sandbox = payload.get("sandbox_policy")
            sandbox_str = sandbox.get("type") if isinstance(sandbox, dict) else (sandbox if isinstance(sandbox, str) else "")
            approval = payload.get("approval_policy") if isinstance(payload.get("approval_policy"), str) else ""
            if sandbox_str or approval:
                self.permission_mode = "/".join(p for p in (sandbox_str, approval) if p)
            return []
        if rtype == "event_msg":
            return self._event_msg(payload, base)
        if rtype == "response_item":
            return self._response_item(payload, base)
        return []

    def _event_msg(self, payload, base):
        ptype = payload.get("type")
        if ptype == "task_started":
            self.open_turn = True
            return []
        if ptype == "task_complete":
            self.open_turn = False
            if not (isinstance(self.pending_action, dict) and self.pending_action.get("name") == "request_user_input_async"):
                self.pending_action = None
            return []
        if ptype == "turn_aborted":
            self.open_turn = False
            self.pending_asks.clear()
            self.pending_action = None
            self.last_assistant_text = ""
            return [dict(base, kind="status", status="interrupted", text="Interrupted")]
        if ptype == "thread_settings_applied":
            model = payload.get("model")
            if isinstance(model, str) and model:
                self.model = model
            effort = payload.get("reasoning_effort") or payload.get("effort")
            if isinstance(effort, str) and effort:
                self.effort = effort
            self.picker_seq += 1
            return [dict(base, kind="picker_done", seq=self.picker_seq)]
        if ptype == "token_count":
            info = payload.get("info") if isinstance(payload.get("info"), dict) else {}
            last = info.get("last_token_usage") if isinstance(info.get("last_token_usage"), dict) else {}
            used = last.get("input_tokens")
            window = info.get("model_context_window")
            if isinstance(used, int) and isinstance(window, int) and window > 0:
                self.context_usage = context_usage_dict(used, window, approx=True)
            return []
        if ptype == "agent_reasoning":
            text = payload.get("text")
            if isinstance(text, str) and text.strip():
                return [dict(base, kind="thinking", text=clip(text.strip(), TEXT_MAX)[0])]
        return []

    def _response_item(self, payload, base):
        ptype = payload.get("type")
        if ptype == "message":
            return self._message(payload, base)
        if ptype == "reasoning":
            summary = payload.get("summary")
            if isinstance(summary, list):
                text = "\n".join(s.get("text", "") for s in summary if isinstance(s, dict) and s.get("text"))
                if text.strip():
                    return [dict(base, kind="thinking", text=clip(text.strip(), TEXT_MAX)[0])]
            return []
        if ptype in ("function_call", "custom_tool_call"):
            return self._tool_call(payload, base, custom=(ptype == "custom_tool_call"))
        if ptype in ("function_call_output", "custom_tool_call_output"):
            return self._tool_output(payload, base)
        return []

    def _message(self, payload, base):
        role = payload.get("role")
        raw = _join_content(payload.get("content"))
        cleaned = OAI_MEM_CITATION_RE.sub("", raw).strip()
        if not cleaned:
            return []
        if role == "user":
            if AGENTS_MD_INSTRUCTIONS_RE.match(cleaned) and "<INSTRUCTIONS>" in cleaned:
                return []
            shell_match = USER_SHELL_CMD_RE.match(cleaned)
            if shell_match:
                cmd = shell_match.group(1).strip()
                res_body = shell_match.group(2).strip()
                exit_m = EXIT_CODE_RE.search(res_body)
                exit_code = int(exit_m.group(1)) if exit_m else None
                out_m = OUTPUT_SECTION_RE.search(res_body)
                out_text = (out_m.group(1) if out_m else res_body).strip()
                clipped_out, cut = clip(out_text, RESULT_MAX)
                call_id = str(payload.get("id") or f"bang-{base.get('at') or ''}")
                self.open_turn = False
                self.pending_asks.clear()
                self.pending_action = None
                self.last_assistant_text = ""
                return [
                    dict(base, kind="user", text=f"!{cmd}" if cmd else "!"),
                    dict(base, kind="tool", id=call_id, name="!", summary=clip(cmd, 160)[0], args={"command": clip(cmd, ARG_MAX)[0]}),
                    dict(
                        base, kind="result", id=call_id, name="!",
                        status=("error" if exit_code not in (None, 0) else "ok"),
                        text=clipped_out, truncated=cut, exit=exit_code,
                    ),
                ]
            self.open_turn = True
            self.pending_asks.clear()
            self.pending_action = None
            self.last_assistant_text = ""
            text = clip(cleaned, TEXT_MAX)[0]
            return [dict(base, kind="user", text=text), *images_from_text(base, text)]
        if role == "assistant":
            text = clip(cleaned, TEXT_MAX)[0]
            self.last_assistant_text = text
            return [dict(base, kind="assistant", text=text, model=self.model), *images_from_text(base, text)]
        return []

    def _tool_call(self, payload, base, *, custom=False):
        call_id = str(payload.get("call_id") or "")
        name = str(payload.get("name") or "tool")[:80]
        raw = payload.get("input") if custom else payload.get("arguments")
        args = {}
        if isinstance(raw, dict):
            args = raw
        elif isinstance(raw, str) and raw.strip():
            try:
                parsed = json.loads(raw)
                args = parsed if isinstance(parsed, dict) else {"input": raw}
            except ValueError:
                args = {"input": raw}
        shown = {str(k)[:60]: clip(v, ARG_MAX)[0] if isinstance(v, str) else v for k, v in args.items()}
        if call_id:
            self.pending[call_id] = name
        action = extract_pending_action(call_id, name, args)
        if action:
            self.pending_action = attach_action_meta(action, at=base.get("at") or "", context=self.last_assistant_text)
            if action.get("kind") == "question":
                if call_id:
                    self.pending_asks[call_id] = action
                self.open_turn = True
                return []
        self.open_turn = True
        return [dict(
            base, kind="tool", id=call_id or None, name=name,
            summary=summary_from_dict(args, SUMMARY_KEYS),
            args=json.loads(json.dumps(shown, ensure_ascii=False, default=str)),
        )]

    def _tool_output(self, payload, base):
        call_id = str(payload.get("call_id") or "")
        name = self.pending.pop(call_id, "")
        if self.pending_action and (not call_id or self.pending_action.get("id") == call_id or self.pending_action.get("name") == name):
            self.pending_action = None
        raw = payload.get("output")
        exit_code = None
        body = ""
        if isinstance(raw, str):
            body = raw
            if raw.lstrip().startswith("{"):
                try:
                    parsed = json.loads(raw)
                    if isinstance(parsed, dict):
                        if isinstance(parsed.get("output"), str):
                            body = parsed["output"]
                        meta = parsed.get("metadata")
                        if isinstance(meta, dict) and isinstance(meta.get("exit_code"), int):
                            exit_code = meta["exit_code"]
                except ValueError:
                    pass
        elif raw is not None:
            body = json.dumps(raw, ensure_ascii=False, default=str)
        text, cut = clip(body.strip(), RESULT_MAX)
        status = "error" if exit_code not in (None, 0) else "ok"
        ask_action = self.pending_asks.pop(call_id, None) if call_id else None
        if ask_action:
            return [build_ask_history_event(ask_action, text, status=status, base=base)]
        return [dict(base, kind="result", id=call_id or None, name=name, status=status, text=text, truncated=cut, exit=exit_code)]


def parse_lines(lines):
    parser = Parser()
    out = []
    for line in lines:
        try:
            out.extend(parser.feed(json.loads(line)))
        except ValueError:
            continue
    return out
