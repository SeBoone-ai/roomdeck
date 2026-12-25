"""Per-CLI transcript readers that turn each CLI's own JSONL log into the deck's chat events."""

from datetime import datetime
import json
import re

TEXT_MAX = 20_000
RESULT_MAX = 4_000
ARG_MAX = 600
SUMMARY_MAX = 160
IMAGES_PER_EVENT = 12
IMAGE_PATH_RE = re.compile(
    r"(?<![\w.~/-])((?:~|/)[^\s'\"`<>()\[\]{}|,、。「」『』（）]*?\.(?:png|jpe?g|gif|webp))(?![\w])", re.I)


def clip(text, limit):
    text = text if isinstance(text, str) else ""
    return (text[:limit] + "…", True) if len(text) > limit else (text, False)


def image_paths(text):
    found = []
    for match in IMAGE_PATH_RE.finditer(text or ""):
        path = match.group(1)
        if path not in found:
            found.append(path)
        if len(found) >= IMAGES_PER_EVENT:
            break
    return found


def images_from_text(base, text):
    return [dict(base, kind="image", path=path) for path in image_paths(text)]


QUESTION_TOOLS = {"AskUserQuestion", "request_user_input_async", "request_user_input", "ask_question"}
PLAN_APPROVAL_TOOLS = {"ExitPlanMode"}
INTERNAL_TAG_RE = re.compile(r"\s*<(?:task-notification|oai-mem-citation)\b[^>]*>.*?</(?:task-notification|oai-mem-citation)>\s*", re.S)


def _clean_text(value):
    return INTERNAL_TAG_RE.sub("", value).strip() if isinstance(value, str) else ""


def parse_iso_timestamp(value):
    """Parse an ISO8601 timestamp string into epoch seconds, or return None."""
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(raw).timestamp()
    except ValueError:
        return None


def attach_action_meta(action, *, at="", context=""):
    """Attach timestamp and preceding assistant context to a pending_action dict."""
    if not isinstance(action, dict):
        return action
    if at:
        action["at"] = at
        ts = parse_iso_timestamp(at)
        if ts is not None:
            action["ts"] = ts
    if context:
        action["context"] = clip(context, 4_000)[0]
    return action


def extract_pending_action(call_id, name, args):
    """Build a normalized pending_action dict for native question or plan-approval tools."""
    if name in PLAN_APPROVAL_TOOLS:
        return {"kind": "plan_approval", "id": call_id or "plan", "name": name, "summary": "Approve this plan?"}
    if name not in QUESTION_TOOLS or not isinstance(args, dict):
        return None
    raw_qs = args.get("questions")
    if not isinstance(raw_qs, list) or not raw_qs:
        return None
    questions = []
    for item in raw_qs[:6]:
        if not isinstance(item, dict):
            continue
        q_text = _clean_text(item.get("question") or "")
        header = _clean_text(item.get("header") or "")
        multi = bool(item.get("multiSelect") or item.get("is_multi_select"))
        opts = []
        for opt in (item.get("options") or [])[:9]:
            if isinstance(opt, str):
                label = _clean_text(opt)
                if label:
                    opts.append({"label": clip(label, 120)[0], "description": ""})
            elif isinstance(opt, dict):
                label = _clean_text(opt.get("label") or opt.get("text") or "")
                desc = _clean_text(opt.get("description") or "")
                if label:
                    opts.append({"label": clip(label, 120)[0], "description": clip(desc, 160)[0]})
        if q_text or opts:
            questions.append({"question": clip(q_text, 400)[0], "header": clip(header, 60)[0], "multiSelect": multi, "options": opts})
    if not questions:
        return None
    first = questions[0]
    mode = "choices" if len(questions) == 1 and not first["multiSelect"] and 2 <= len(first["options"]) <= 4 else "terminal"
    return {
        "kind": "question",
        "id": call_id or "question",
        "name": name,
        "mode": mode,
        "questions": questions,
    }


def summary_from_dict(args, keys):
    if not isinstance(args, dict):
        return ""
    for key in keys:
        value = args.get(key)
        if isinstance(value, str) and value.strip():
            return clip(" ".join(value.split()), SUMMARY_MAX)[0]
    return ""


_CLAUDE_ANSWER_PAIR_RE = re.compile(r'"([^"]+)"\s*=\s*"([^"]*)"')


def _parse_answers_map(questions, result_text):
    """Extract per-question answer strings from JSON, Claude formatted text, or plain text."""
    text = (result_text or "").strip()
    if not text:
        return {}
    if text.startswith("{"):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                ans = parsed.get("answers")
                if isinstance(ans, dict):
                    return {str(k): str(v) for k, v in ans.items() if v is not None}
                if isinstance(ans, list):
                    out = {}
                    for idx, item in enumerate(ans):
                        if isinstance(item, dict):
                            q = str(item.get("question") or "")
                            a = str(item.get("answer") or item.get("selected") or "")
                            if q:
                                out[q] = a
                            elif idx < len(questions):
                                out[questions[idx].get("question") or f"q{idx}"] = a
                    if out:
                        return out
                single = parsed.get("answer") or parsed.get("selected")
                if isinstance(single, str) and questions:
                    return {questions[0].get("question") or "": single}
        except ValueError:
            pass
    if "User has answered your questions:" in text:
        pairs = _CLAUDE_ANSWER_PAIR_RE.findall(text)
        if pairs:
            return {q: a for q, a in pairs}
    if len(questions) == 1:
        cleaned = re.sub(r"^(?:User answered|Answer):\s*", "", text, flags=re.I).strip()
        return {questions[0].get("question") or "": cleaned}
    return {}


def _match_selected_options(options, answer_text):
    """Match an answer string against option labels or 1-based indices."""
    if not answer_text or not options:
        return []
    parts = [p.strip() for p in answer_text.split(",") if p.strip()]
    if not parts:
        parts = [answer_text.strip()]
    selected = []
    labels = [o.get("label") or "" for o in options]
    for part in parts:
        matched = None
        if part in labels:
            matched = part
        else:
            m = re.match(r"^(\d+)(?:\.\s*(.*))?$", part)
            if m:
                idx = int(m.group(1)) - 1
                if 0 <= idx < len(labels):
                    matched = labels[idx]
        if matched and matched not in selected:
            selected.append(matched)
    if not selected and answer_text.strip() in labels:
        selected.append(answer_text.strip())
    return selected


def build_ask_history_event(action, result_text, *, status="ok", base=None):
    """Build a structured inline ask_history event from a completed question tool call."""
    questions = action.get("questions") or []
    answers_map = _parse_answers_map(questions, result_text) if status == "ok" else {}
    enriched = []
    all_selected = []
    all_answers = []
    for idx, q in enumerate(questions):
        q_text = q.get("question") or ""
        opts = q.get("options") or []
        ans = answers_map.get(q_text, "")
        if not ans and len(questions) == 1 and "" in answers_map:
            ans = answers_map[""]
        if not ans and f"q{idx}" in answers_map:
            ans = answers_map[f"q{idx}"]
        sel = _match_selected_options(opts, ans)
        for s in sel:
            if s not in all_selected:
                all_selected.append(s)
        if ans:
            all_answers.append(ans)
        enriched.append({
            "question": q_text,
            "header": q.get("header") or "",
            "multiSelect": bool(q.get("multiSelect")),
            "options": opts,
            "answer": clip(ans, RESULT_MAX)[0] if ans else "",
            "selected": sel,
        })
    first_q = enriched[0] if enriched else {"question": "", "options": [], "answer": "", "selected": []}
    overall_answer = ", ".join(all_answers) if all_answers else ("" if status == "ok" else clip(result_text or "", RESULT_MAX)[0])
    ev = dict(base or {})
    ev.update({
        "kind": "ask_history",
        "id": action.get("id") or "question",
        "name": action.get("name") or "",
        "status": status,
        "question": first_q["question"],
        "options": first_q["options"],
        "questions": enriched,
        "answer": overall_answer,
        "selected": all_selected,
    })
    return ev


def context_usage_dict(used, window, *, approx=False):
    """Build a normalized context-usage dict from token counts and window size."""
    if not isinstance(used, int) or not isinstance(window, int) or used < 0 or window <= 0:
        return None
    pct = min(100.0, round((used * 100.0) / window, 1))
    return {"used": used, "window": window, "percent": pct, "approx": bool(approx)}
