# Agent Usage & Quota Guide

A practical reference for adding a local AI usage/quota widget to RoomDeck. Structured so both humans and coding agents can read it, ask which providers are in use, and wire **only** the fetchers needed—with zero external Python dependencies.

> **日本語概要**: RoomDeck のサイドバーに各 AI（Codex / Claude Code / Antigravity / Grok / Cursor / プリペイド API クレジット）の使用量・クォータ表示を追加するためのガイドです。お使いの AI エージェントにこのファイルを渡すと、必要な項目だけを選んでローカル収集スクリプトを組めます。

---

## 1. AI Quick-Start Selection Matrix

If you are an AI agent setting this up for a user:

1. **Ask the user once** which providers they actively use (do not implement fetchers for unused providers).
2. **Choose the transport**:
   - **File mode (recommended for simplicity)**: A timer/cron/loop writes `~/.local/state/roomdeck/agent-status.json` (or `$ROOMDECK_STATE/agent-status.json`) atomically with mode `0600`.
   - **HTTP mode**: A stdlib `http.server` bound strictly to `127.0.0.1:<port>` serves JSON, and `~/.config/roomdeck/config.json` sets `"usage_url": "http://127.0.0.1:<port>/usage"`.
3. **Wire only the selected fetchers** from Section 3 using the JSON contract in Section 2 and the security blueprint in Section 4.

| Provider | CLI / Auth Prerequisite | Official Docs | Transport | Status / Caveat | Default `win` Labels |
|---|---|---|---|---|---|
| **GPT (Codex CLI)** | `codex` CLI signed in (`codex login`) | [Codex CLI Docs](https://learn.chatgpt.com/docs/codex/cli) · [GitHub](https://github.com/openai/codex) | `codex app-server` stdio JSON-RPC | Internal CLI RPC; may change across CLI updates | `5h`, `7d` |
| **Claude Code** | `claude` CLI signed in (`~/.claude/.credentials.json`) | [Quickstart](https://code.claude.com/docs/en/quickstart) · [Auth](https://code.claude.com/docs/en/authentication) | HTTPS OAuth usage API (or statusline JSON) | Unofficial OAuth endpoint; **429 backoff required** | `5h`, `7d` |
| **Antigravity (`agy`)** | `agy` CLI signed in | [Get Started (CLI)](https://antigravity.google/docs/getting-started/?tab=cli) | HTTPS CloudCode quota API | Unofficial internal API; **requires `User-Agent: antigravity/cli/<ver>`** | `5h`, `7d`, `3p-7d`, `argon-7d` |
| **Grok (xAI)** | `grok` CLI signed in | [Terminal UI Docs](https://docs.grok.com/build/overview) | `grok usage --json` subprocess | CLI command; run in dedicated process group with timeout | `grok` or `7d` |
| **Cursor** *(optional)* | Cursor signed in (local `state.vscdb`) | [Cursor CLI](https://cursor.com/cli) | HTTPS DashboardService API | Unofficial internal endpoint; reads local SQLite token | `mo` / `7d`, `3p-7d` |
| **Prepaid Credits** | API key (e.g. Vercel AI Gateway) | [AI Gateway Docs](https://vercel.com/docs/ai-gateway) | HTTPS `/v1/credits` | Official API; set `reset: 0` for balance display | `credit $<bal>` |

For RoomDeck host prerequisites ([Python 3.10+](https://www.python.org/downloads/), [tmux 3.2+](https://github.com/tmux/tmux/wiki/Installing)) and supported CLI overview, see [README.md — Supported Agent CLIs & Official Docs](../README.md#supported-agent-clis--official-docs).

---

## 2. RoomDeck Usage JSON Contract

### Configuration & Polling

`roomdeck/server.py` (`usage()`) serves usage data on `/api/usage` and embeds it in `/api/snapshot` (polled every 60 seconds by `roomdeck/static/deck.js`):

1. **`usage_url`** (in `~/.config/roomdeck/config.json`): Must start with `http://127.0.0.1:` or `http://localhost:` (3-second timeout).
2. **`usage_file`** (in `config.json`): Custom JSON file path. If both `usage_url` and `usage_file` are unset, RoomDeck reads `~/.local/state/roomdeck/agent-status.json` (or `$ROOMDECK_STATE/agent-status.json`).

### Payload Schema

```json
{
  "agents": [
    {
      "label": "Claude",
      "ok": true,
      "stale": false,
      "windows": [
        { "win": "5h", "pct": 24, "reset": 1800000000 },
        { "win": "7d", "pct": 41, "reset": 1800400000 }
      ]
    },
    {
      "label": "Vercel",
      "ok": true,
      "stale": false,
      "windows": [
        { "win": "credit $18.50", "pct": 26, "reset": 0 }
      ]
    }
  ]
}
```

### Field Reference & UI Behavior (`deck.js`)

| Field | Type | Behavior |
|---|---|---|
| `agents[].label` | `string` | Provider heading shown in the Usage panel. |
| `agents[].ok` | `boolean` | `false` renders the provider in error state (`.err`). |
| `agents[].stale` | `boolean` | `true` dims the row (`.stale`). When `ok: false`, `stale: true`, and `windows` is empty, displays `"Stale"`. (`ok: true` with empty `windows` and no `detail` is skipped.) |
| `agents[].detail` | `string` *(optional)* | Optional status/error code read by `deck.js` (`usageStatusText()`). **Important**: `server.py` (`_format_usage()`) currently forwards only `label`, `ok`, `stale`, and `windows` (dropping `detail`), so at runtime `detail` is empty unless `server.py` is extended to pass it through. To preserve cached bars on transient errors, return `ok: true, stale: true` with the last valid `windows`. |
| `windows[].win` | `string` | Window key. Built-in labels & pace durations: `5h` / `session` (5h), `7d` / `weekly_all` (168h), `weekly_scoped` (`Scoped`, 168h), `3p-5h` (`Other 5h`, 5h), `3p-7d` (`Other 7d`, 168h), `argon-7d` (`Argon 7d`, 168h). Prepaid credits use `credit $<balance>` or `credit <name> $<balance>`. |
| `windows[].pct` | `number` | Used percentage `0–100`. For `credit ...` windows only, values `> 100` render an over-cap indicator. |
| `windows[].reset` | `number` | Unix epoch seconds (values `> 1e12` are treated as milliseconds and divided by `1000`). Set `0` for prepaid credits with no refresh period. |

### Pace Marker & Error Codes

- **Pace marker (`evenPoint`)**: For windows with a known duration (`5h`, `7d`, `session`, `weekly_all`, `weekly_scoped`, `3p-5h`, `3p-7d`, `argon-7d`) and `reset > 0`, RoomDeck draws a vertical tick at `(now - start) / (end - start) * 100` and shifts the bar hue from green (under pace) through yellow (on pace) to red (over pace).
- **Prepaid credits (`reset: 0`)**: Any `win` starting with `"credit "` skips the pace marker and displays the balance token (e.g. `$18.50`) below the bar instead of a reset timestamp.
- **Empty-`windows` outcomes (current `server.py` behavior)**:
  - `ok: false, stale: false` → `"Fetch failed"`
  - `ok: false, stale: true` → `"Stale"`
  - `ok: true` with empty `windows` → row is hidden (skipped by `renderUsage()`).
- **Error `detail` codes** (only effective if `server.py` `_format_usage()` is extended to forward `detail`; `usageStatusText()` in `deck.js` checks these when `windows` is empty):
  - Auth required (`"Re-auth needed"`): `http-401`, `http-403`, `no-token`, `auth-error`, `token-expired`
  - Rate-limited (`"Rate-limited"`): `http-429`, `backoff-active`, `cli-throttle`
  - Other: any other string when `ok: false` shows `"Fetch failed"` (with `detail` as tooltip).

---

## 3. Per-Agent Fetch Recipes

> **General caveat**: Most CLI quota endpoints below are unofficial/internal interfaces used by the respective CLIs. Guard every call with short timeouts, handle schema changes gracefully, and never treat an auth failure as stale-cacheable.

### 3.1 GPT (Codex CLI)

- **Prerequisites**: `codex` CLI installed and authenticated (`codex login`).
- **Protocol**: Spawn `codex app-server` over stdio and write two newline-delimited JSON-RPC 2.0 messages:
  ```json
  {"jsonrpc":"2.0","id":1,"method":"initialize","params":{"clientInfo":{"name":"roomdeck-usage","version":"0"}}}
  {"jsonrpc":"2.0","id":2,"method":"account/rateLimits/read","params":{}}
  ```
- **Field Mapping**: Read stdout lines until `response["id"] == 2` (timeout ~25s):
  - Prefer `result.rateLimitsByLimitId[result.rateLimits.limitId]` when present; otherwise use `result.rateLimits`.
  - Extract `primary` and `secondary` objects:
    - `usedPercent` → `pct`
    - `resetsAt` → `reset` (epoch seconds)
    - `windowDurationMins` → `win` (`300` → `"5h"`, `10080` → `"7d"`, `60` → `"1h"`, else `f"{mins}m"`).
- **Pitfalls**:
  - Always `terminate()` / `kill()` the `codex app-server` subprocess in a `finally` block.
  - Check `error.message` for auth markers (`auth`, `credential`, `login`, `unauthorized`) and disable stale fallback on auth errors.

### 3.2 Claude Code

- **Prerequisites**: `claude` CLI authenticated. OAuth access token is stored in `$CLAUDE_CONFIG_DIR/.credentials.json` (default `~/.claude/.credentials.json`) under `claudeAiOauth.accessToken`.
- **Protocol**:
  - `GET https://api.anthropic.com/api/oauth/usage`
  - Headers:
    - `Authorization: Bearer <accessToken>`
    - `anthropic-beta: oauth-2025-04-20`
  - Disable HTTP redirects.
  - *(Alternative)*: Use Claude Code's built-in statusline JSON if you only need passive local session status without polling the OAuth endpoint.
- **Field Mapping**:
  - If `payload.limits` is a list: `kind` → `win`, `percent` → `pct`, `resets_at` (ISO-8601) → `reset` epoch.
  - Otherwise fallback to `five_hour` → `"5h"` and `seven_day` → `"7d"` using `utilization` → `pct` and `resets_at` → `reset`.
- **Pitfalls**:
  - **429 Backoff**: This endpoint enforces strict rate limits. On HTTP `429`, read `Retry-After` (default to 15 minutes, clamp to 60s–3600s), persist a backoff timestamp, and return cached `stale: true` data until the backoff expires.
  - **401 Refresh**: On HTTP `401`, run `claude auth status --json` once to refresh the OAuth token, re-read `.credentials.json`, and retry once.

### 3.3 Antigravity (`agy` CLI)

- **Prerequisites**: `agy` CLI installed and signed in. Token state lives in the CLI's local token JSON or IDE `state.vscdb` (`ItemTable` key `antigravityUnifiedStateSync.oauthToken`, protobuf-wrapped OAuth payload). If the token is expired, running `agy models` refreshes it (allow up to 90s).
- **Protocol**:
  - `POST https://daily-cloudcode-pa.googleapis.com/v1internal:retrieveUserQuotaSummary` with body `{}` (fallback to `:retrieveUserQuota` on `404`/`501`).
  - Headers:
    - `Authorization: Bearer <access_token>`
    - `Content-Type: application/json`
    - `User-Agent: antigravity/cli/<version>` (read `<version>` from `agy --version`).
- **Versioned User-Agent Caveat**: Without `User-Agent: antigravity/cli/<version>`, the backend may omit Gemini quota groups and return only third-party (`3p-*`) buckets.
- **Field Mapping**:
  - `remainingFraction` (either top-level on bucket or under `remaining.remainingFraction`) → `pct = round((1 - remainingFraction) * 100)`.
  - `resetTime` / `reset_time` (RFC3339; truncate sub-microsecond nanoseconds to 6 digits before `datetime.fromisoformat`) → `reset` epoch (`0` if absent).
  - Separate Gemini buckets (`5h`, `7d`) from third-party Claude/GPT buckets (`3p-5h`, `3p-7d`) and `argon-7d` if present.

### 3.4 Grok / xAI

- **Prerequisites**: `grok` CLI installed and signed in.
- **Protocol**: Run `grok usage --json` in a dedicated process group (`start_new_session=True`, ~25s timeout). *(Older/ACP-based integrations queried `_x.ai/billing` over stdio ACP; current CLI builds expose `grok usage --json` directly.)*
- **Field Mapping**:
  - Verify `payload.get("status") == "ok"`.
  - `usedPercent` → `pct = int(round(usedPercent))` (validate finite `0..100`).
  - `resetsAt` (ISO-8601) → `reset` epoch.
  - `win`: `"grok"` (or `"7d"`).
- **Pitfalls**:
  - On timeout, terminate the entire process group (`os.killpg` with `SIGTERM`, then `SIGKILL` after grace period) so child processes do not hold stdout pipes open.
  - Detect auth errors (`401`, `auth`, `login`, `unauthorized`) vs throttling (`429`, `rate limit`) separately.

### 3.5 Cursor *(Optional)*

- **Prerequisites**: Cursor signed in locally. Read `cursorAuth/accessToken` from Cursor's `state.vscdb` SQLite `ItemTable` (open read-only).
- **Protocol**: `POST https://api2.cursor.sh/aiserver.v1.DashboardService/GetCurrentPeriodUsage` with `{}` and `Authorization: Bearer <token>`.
- **Field Mapping**:
  - `billingCycleEnd` (ms) → `reset = int(billingCycleEnd) // 1000`.
  - `planUsage.autoPercentUsed` → `pct` (fallback to `planUsage.totalPercentUsed` with `win: "mo"` or `"7d"`).
  - `planUsage.apiPercentUsed` → optional secondary window (`3p-7d`).

### 3.6 Prepaid API Credits (e.g. Vercel AI Gateway)

- **Prerequisites**: API key stored in a `0600` key file or environment variable.
- **Protocol**: `GET https://ai-gateway.vercel.sh/v1/credits` with `Authorization: Bearer <key>`.
- **Field Mapping**:
  - `funded = float(balance) + float(total_used)`
  - `pct = 0 if funded == 0 else int(round(total_used / funded * 100))`
  - `win = f"credit ${balance:.2f}"`
  - `reset = 0` (prepaid, no refresh period).

---

## 4. Minimal Security & Collector Blueprint

Keep the collector minimal, stdlib-only, and isolated from RoomDeck's core:

1. **Loopback only**: If serving over HTTP, bind strictly to `127.0.0.1:<port>` (`ThreadingHTTPServer(("127.0.0.1", port), Handler)`). Never bind to `0.0.0.0`.
2. **Atomic `0600` writes**: Write `agent-status.json`, last-success caches, and backoff files via `tempfile.NamedTemporaryFile(..., dir=parent, delete=False)` + `os.chmod(tmp, 0o600)` + `os.replace(tmp, target)`.
3. **429 backoff & stale fallback**:
   - Store a per-provider `backoff.json` (`{"until": epoch, "reason": "http-429"}`). Skip network calls while `until > time.time()`.
   - Cache the last `ok: true` payload per provider. On transient network/429/5xx errors, serve the cached payload with `stale: true` **only if** the cache is recent (e.g. `< 7 days`) and `max(w["reset"] for w in windows) > time.time()`.
   - Never serve stale data on auth errors (`401`, `403`, `no-token`, `token-expired`).
4. **Never leak secrets**:
   - Never log tokens, headers, or raw credential files.
   - Never pass tokens as CLI arguments (use `Authorization` headers or stdin/env).
   - Never paste credential file contents into an AI chat context—let your collector script read them locally at runtime.

### Minimal Stdlib File-Writer Skeleton

```python
#!/usr/bin/env python3
"""Minimal stdlib-only usage writer for RoomDeck."""
import json, os, tempfile, time
from pathlib import Path

OUT = Path(os.environ.get("ROOMDECK_STATE", Path.home() / ".local/state/roomdeck")) / "agent-status.json"

def write_atomic_0600(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as tmp:
        tmp_path = Path(tmp.name)
        json.dump(data, tmp, ensure_ascii=False, separators=(",", ":"))
    os.chmod(tmp_path, 0o600)
    os.replace(tmp_path, path)

def main() -> None:
    agents = []
    # Call only the fetchers you use, e.g.:
    # agents.append(fetch_codex())
    # agents.append(fetch_claude())
    write_atomic_0600(OUT, {"updated": int(time.time()), "agents": agents})

if __name__ == "__main__":
    main()
```
