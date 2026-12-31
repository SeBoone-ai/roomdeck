# RoomDeck

AIに頼んだ仕事を一覧にして、返事を待っている仕事から答えられます。

**[インストールせずに試す（HTMLをダウンロード）](https://github.com/SeBoone-ai/roomdeck/raw/refs/heads/main/roomdeck/static/try.html)** · **[最新リリース ZIP (v0.7.0)](https://github.com/SeBoone-ai/roomdeck/releases/latest)** · **[自分のPCで使う](#自分のpcで使う)**
リリース ZIP を使う場合は、展開したフォルダの `roomdeck/static/try.html` を開いてもお試しいただけます。読書会の案内の返事を選ぶと、案内文が変わります。ログイン・AI利用料は不要です。日本語と英語を切り替えられます。

## 自分のPCで使う

PCのファイルを操作できるAIに、この一行を送ってください。

```text
https://github.com/SeBoone-ai/roomdeck 使えるようにして
```

Git を使わずに始めたい場合は、[最新のリリース ZIP（v0.7.0）](https://github.com/SeBoone-ai/roomdeck/releases/latest) をダウンロードして展開したフォルダをそのAIで開いてから、同じ依頼を送ることもできます。ブラウザのチャットだけ使っている方は、操作例の「自分のPCで使う」でご自身のOSを選んでください。

初回の「AIに頼む」画面には、インストール済みのAIが表示されます。初めての依頼を書いて送り、開いた端末でサインインとフォルダ承認を済ませ、AIの入力欄が出たら「依頼文を貼る」を押し、内容を確認して Enter で送ります。端末上部の「依頼一覧」で戻れます。サインインや作業フォルダの確認を求められたら、ご本人がその画面で進めてください。AI未導入の場合は「使うAIを設定する」から始めます。同じPCでの利用にTailscaleは不要です。実際の依頼を送ると、選んだAIがその提供元に接続し、契約条件が適用されます。

In English: open the downloadable demo, then select **Use on my computer**. If you already use an agent that can operate your PC, ask it: `https://github.com/SeBoone-ai/roomdeck Set it up for me`, or download the latest release ZIP (`v0.7.0`) from [Releases](https://github.com/SeBoone-ai/roomdeck/releases/latest) and pass the extracted folder to your agent. [Agent setup guide](AGENTS.md#set-up-roomdeck-for-a-user)

## Launch from source / 手動で起動する場合

Python 3.10+ and tmux 3.2+ must be installed in the environment that runs RoomDeck. On Windows, run `wsl.exe -l -v` in PowerShell and choose a user distribution marked 2. From the extracted folder use `.\launch.ps1 -Distribution Debian` (replace Debian with its listed name). If PowerShell script execution is restricted, use `wsl.exe -d Debian --exec sh ./launch.sh`. Open the printed URL in your Windows browser. Install and sign in to your AI inside that same distribution.

From the clone or extracted source folder:

| Platform | Command |
|---|---|
| macOS, Linux, or inside WSL2 | `sh launch.sh` |
| Windows PowerShell, with a default WSL2 distribution | `.\launch.ps1` |

The launcher installs a per-user copy and prints the local browser URL. A fresh deck opens **Your AI tasks**. Choose an installed AI. Codex and Claude Code offer a draft held on the private tmux socket and carried over to the room's single-row `#task-guide` bar (`Paste request`). Paste it once the AI accepts input, then press Enter. Other clients, including Gemini, use manual terminal entry. Gemini-specific progress detection is unverified. Status labels describe recognized screens. An input-ready screen alone cannot establish that an answer arrived. **Open terminal view** shows the local **main** shell and the advanced room controls. The server keeps running when the terminal closes, while the host OS or WSL distribution is running.

## Next launch and updates / 再起動と更新

Run the same command again to reuse the running deck. If setup selected a versioned Python, keep the same `ROOMDECK_PYTHON` interpreter path. After discarding the downloaded source, run `sh "$HOME/.local/share/roomdeck/current/launch.sh"` in the host shell (inside WSL2 on Windows). For an update run the launcher from the **new** source folder. The installer stages and verifies the application before switching its installed copy. If startup fails, read the error, correct the cause and repeat. Replacing the web server briefly disconnects the browser. Its tmux rooms live independently.

- Program versions and the current version link live in `~/.local/share/roomdeck/`. No pip, npm or administrator rights are required for RoomDeck itself.
- Room settings come from `~/.config/roomdeck/config.json` when present. Fresh installs use built-in defaults. Custom shortcuts, clients and site rules remain user-owned. The [example config](config.example.json) shows the manual server defaults. For the launcher, use its printed port in any explicit local origins.
- Runtime files live in `~/.local/state/roomdeck/`. The launcher uses a dedicated tmux socket here. To use rooms previously started on another socket, explicitly supply its absolute path with `ROOMDECK_TMUX_SOCKET`.
- The launcher binds to `127.0.0.1` on port `7691`. If another program owns the port, the launcher reports the conflict. The setup agent can retry with a free port, for example `ROOMDECK_PORT=7692 sh launch.sh` inside the host shell. Use that setting on later launches. Custom site rules must permit the printed local address and origin. `ROOMDECK_CONFIG` and `ROOMDECK_STATE` override their respective paths.
- To stop the managed web server while retaining rooms, run `sh launch.sh --stop` (Windows: `.\launch.ps1 -Stop`) with the same environment used to launch it. After a reboot or WSL shutdown, rerun the launcher. Terminal processes end when their host shuts down.

Each new task starts in a separate directory under the state directory’s `work/`. Choose an existing absolute project directory to share files deliberately. A working directory does not restrict what your AI account can access. Closing a task discards the terminal and pending draft, frees its room number and leaves its working files in place.

### Verification scope

RoomDeck is checked on Linux using tmux, Chromium and local stand-in clients. For `v0.7.0`, desktop (1440px, 1024px) and mobile (390px) checks exercise the Deck, TaskBoard schedule timeline and side view (`/board`), Foundry Live/Kanban and side view (`/foundry`), and the 20 themes with effects. The **Codex submit pause** (`paste_settle_s=0.15`, `enter_pause_s=0.25`) is verified on a live Codex CLI TUI (`codex-cli 0.178.0`, single-line and multiline submit) on `v0.6.0`. The following remain **unverified** in a live environment:

- **macOS live run** (native macOS Terminal → Safari has not been verified; testing has been performed on Linux/WSL2 only).
- **Real phone browser** (mobile layout is checked in desktop Chromium at 390px viewport width only).
- Windows 11 PowerShell → WSL2 → Windows browser end-to-end provider sign-in, approvals, and actual provider answers require separate manual verification.

### Supported Agent CLIs & Official Docs

Host prerequisites: [Python 3.10+](https://www.python.org/downloads/) and [tmux 3.2+](https://github.com/tmux/tmux/wiki/Installing) (see [AGENTS.md](AGENTS.md#resolve-missing-prerequisites) for OS package-manager commands). RoomDeck does not install or authenticate AI CLIs for you; use the official vendor docs below to install and sign in inside the same OS/WSL2 environment:

| Agent CLI | Command | Official Install & Docs | Auth & RoomDeck Support |
|---|---|---|---|
| **Claude Code** (Anthropic) | `claude` | [Quickstart](https://code.claude.com/docs/en/quickstart) · [Auth](https://code.claude.com/docs/en/authentication) | Browser/OAuth sign-in; draft paste, hooks, and chat log parser |
| **Codex CLI** (OpenAI) | `codex` | [Codex CLI Docs](https://learn.chatgpt.com/docs/codex/cli) · [GitHub](https://github.com/openai/codex) | `codex login` (ChatGPT plan or API key); draft paste (submit pause verified on `codex-cli 0.178.0`), hooks, and chat log parser |
| **Antigravity CLI** (Google) | `agy` | [Get Started (CLI)](https://antigravity.google/docs/getting-started/?tab=cli) | Google Account sign-in; chat log parser (`presence/` lock-based open-conversation detection) |
| **Grok CLI** (xAI) | `grok` | [Terminal UI Docs](https://docs.grok.com/build/overview) | Account sign-in (`grok` / `grok login --device-auth` or `XAI_API_KEY`); interactive TUI |
| **Cursor** *(optional)* | `cursor-agent` / `agent` | [Cursor CLI](https://cursor.com/cli) | Optional custom client in `config.json`; supported in usage widget |
| **Vercel AI Gateway** *(optional)* | — | [AI Gateway Docs](https://vercel.com/docs/ai-gateway) | Optional prepaid API credit tracking in usage widget |

See the [Agent Usage & Quota Guide](docs/agent-usage-guide.md) to wire local usage/quota bars for any of the providers above.

### Stack defaults and optional settings

A **fresh install** via `sh launch.sh` (Windows: `.\launch.ps1`) writes `~/.config/roomdeck/config.json` with `stack.mode: "full"`, enabling **TaskBoard**, **Foundry**, **Project Rooms** (`pj-...`), and conductor maintenance together. Use `sh launch.sh --simple` (`.\launch.ps1 -Simple`) for single-room mode. **Upgrades** from v0.5.0 or manual direct server runs (`python3 -m roomdeck.server`) keep missing keys **OFF** until you run `sh launch.sh --full` (`.\launch.ps1 -Full`) — which backs up your config and preserves explicit `false` values — or enable individual sections below.

With `rooms.clients`, map a room type to its executable and arguments. The new-room menu lists commands found on the server's PATH and the local shell. With `commands`, set shortcut buttons (`id`, `label`, `text`).

- **Bundled TaskBoard (ON on fresh launcher install; OFF when key is missing)**: Enabled automatically on fresh `sh launch.sh` installs, or manually via `"taskboard": {"enabled": true}` in `~/.config/roomdeck/config.json`. When enabled, `/board` and `bin/roomdeck-board` provide a local SQLite task board (`WAL` mode, `0700`/`0600` permissions, optimistic locking, strict CSP) with **Schedule**, **Metrics**, and **Artifacts** views (`Day` / `Week`, zoom, due dates, `after` dependency arrows, local KPI/throughput metrics, safe `http`/`https` task URLs) and a right side view (**Details** and **Room** tabs). While disabled, `/board` and `/api/board/*` return `404` and no database is created. See the [Bundled TaskBoard Guide](docs/taskboard.md).
- **Foundry overview (ON on fresh launcher install; OFF when key is missing)**: Enabled automatically on fresh `sh launch.sh` installs, or manually via `"foundry": {"enabled": true}` in `~/.config/roomdeck/config.json`. When enabled, `/foundry` shows **Live** workflow bands (`Projects | Waiting | Plan | Build | Review | Done`, with contiguous dependency chains sorted dynamically by live urgency) and a 5-column **Kanban** board (`Open | Doing | Waiting | Needs you | Done`), with a right side view to inspect details, view a live room, or answer **Remind** cards via same-origin `ref`-guarded embeds. While disabled, `/foundry` and `/api/foundry` return `404`. See the [Foundry Guide](docs/foundry.md).
- **Project Rooms (ON on fresh launcher install; OFF when key is missing)**: Enabled when both `taskboard.enabled` and `project_rooms.enabled` are `true`. Gives each TaskBoard project a lasting `pj-...` room managed via `bin/roomdeck-project`. See the [Conductor Mode Setup Guide](docs/conductor-mode.md).
- **Usage/Quota widget**: Read `usage_file` (default `~/.local/state/roomdeck/agent-status.json`) or an explicitly configured local `usage_url`. For example:

```json
{"agents":[{"label":"Claude","ok":true,"windows":[{"win":"5h","pct":24,"reset":1800000000}]}]}
```

See the [Agent Usage & Quota Guide](docs/agent-usage-guide.md) for the full JSON contract and per-agent fetch recipes (you can pass that guide to your AI and have it wire only the providers you use).

## How RoomDeck is maintained / 保守しやすい理由

The platform entry points share the same Python installer. Updates replace program files as a unit. Configuration and terminal sessions live outside the installed program. The room lifecycle is in [room.py](roomdeck/room.py), the HTTP and terminal stream in [server.py](roomdeck/server.py), the optional TaskBoard in [board/](roomdeck/board/), and browser behavior in [static/](roomdeck/static/). [Tests](tests/) cover these boundaries and the installation lifecycle.

![RoomDeck screenshot](docs/screenshot.png)

![Foundry Live and Kanban demo](docs/foundry-demo.gif)

*Captured from the real v0.7.0 `/foundry` page using synthetic demo data (isolated state and rooms). / v0.7.0 の実際の `/foundry` 画面をダミーデータで撮影したものです。*

- **Zero external dependencies**: Python 3 standard library + Vanilla HTML/JS/CSS + `tmux` only. No `npm`, no `pip`, no `ttyd`.
- **Chat-first UI with 3 CLI parsers**: Log- and hook-driven chat stream for `Claude Code`, `Codex CLI`, and `Antigravity CLI`, with a per-room and global **Deck / Terminal** toggle (terminal kept for troubleshooting), comfortable prose typography (`1.75` line-height and `5px` list spacing), animated active thinking indicator, one-click question/approval/cancel buttons (including TUI `PreToolUse` / Codex confirmation detection), permission mode selection on new rooms, and a side-by-side sanitized Markdown/HTML viewer.
- **Safer approval dialogs**: Approval prompts render full `<pre>` command previews, verify the command server-side before approving (`verify_dialog_command`), and enforce a 500ms misclick guard on approval buttons.
- **Refreshed left menu & Remind queue**: Full-width 2-tab sidebar (**Rooms** and **Remind**), compact single-line room rows, collapsible work rooms under `conductor` that still keep working, waiting, open, failed, and crashed rooms visible when folded, a collapsible Usage panel (hides both body and resizer when folded), a single-row `#task-guide` bar when launching from Tasks, a confirmation dialog before starting closed rooms or dismissing all proposals, a compact 4-column usage panel, and **Remind** sections that keep informational **Notices** (no Yes/No answer required) separate from reply-needed asks and next-step proposals, plus a toggleable history of the latest 10 dismissed notices (`seen-notices.json`).
- **Bundled TaskBoard (`taskboard.enabled`; ON on fresh launcher install, OFF when key is missing)**: Lightweight local SQLite task board (`WAL` mode, `PRAGMA user_version = 1` with additive `task_dates` side table for v0.6.0 rollback safety, `0700`/`0600` permissions) exposed at `/board` and `/api/board/*` with the `bin/roomdeck-board` CLI. Switches between **Schedule** (due dates, `after` arrows, pinned **Needs you** rows, right side view), **Metrics** (local KPIs, 14-day completions, state/project breakdown), and **Artifacts** (safe `http`/`https` URLs attached to tasks). See [docs/taskboard.md](docs/taskboard.md).
- **Talk / Conductor / Project Room / Worker split & stack modes**: Fresh `sh launch.sh` (`.\launch.ps1`) installs default to `stack.mode: "full"`, splitting into `main` (Talk), `conductor` (`roomdeck-topics`), lasting `pj-...` Project Rooms (`roomdeck-project`), and `room-N` workers with a unified **Remind** tab (`roomdeck-ask`), **Foundry** (`/foundry`), and `status.md` card. Use `sh launch.sh --simple` (`.\launch.ps1 -Simple`) for single-room mode, `sh launch.sh --full` (`.\launch.ps1 -Full`) to upgrade an existing config safely (preserving explicit `false` values), or `sh launch.sh --conductor` (`.\launch.ps1 -Conductor`) to open the `main`/`conductor` pair without modifying `config.json`. Upgrades and direct server runs keep missing-key conductor automation (`conductor.auto_step`, `conductor.notice_window_seconds`, `conductor.idle_handover_close`) **OFF** until enabled; once enabled, the RoomDeck server runs the maintenance loop every 15 seconds. See the [Conductor Mode Setup Guide](docs/conductor-mode.md).
- **Bundled non-destructive skills & any-cwd wrappers**: `install.py` wires `skills/roomdeck-{talk,conductor,project,worker}/SKILL.md` into `~/.agents/skills/` (and `~/.claude/skills/` if present) without overwriting user-edited files (unmodified previously shipped copies refresh on upgrade), and packages `bin/roomdeck-{topics,room,ask,board,project,conductor-step}` so skills work from any project or worktree directory.
- **Built for AI-assisted workflows**:
  - Multi-pane split layout + single-pane mobile mode (`?mobile=1`, with an arrow/`Esc`/`Enter` keypad toggle in the bottom toolbar and a selectable **Menu** pane in the room dropdown) + embed modes (`?embed=1&room=<name>`, `?embed=room&room=<name>&ref=<ref>`, and `?embed=remind`).
  - Native browser scrollback & text selection with auto-copy (`✂` toast), narrow-pane line-wrap joining, and width-independent wrapped URL linking/copying (OSC 8, ANSI underline, and heuristic continuation).
  - Clickable approval & choice menus (`yes`/`no`/`1–5` toolbar + direct click on terminal choices) and an optional Web Audio attention chime (`🔔`/`🔕` toggle) when any room requests approval or the `main` room finishes a turn.
  - Auto-folding of internal agent messages and tool logs, plus user prompt highlighting.
  - Drag-and-drop or paste images and files (documents, code, logs, archives) directly into the active chat or terminal session.
  - 20 built-in 3-tier color themes in 3 groups (**Dark** 8, **Light** 6, **Wa-Modern** 6; `Cursor Dark` default) shared across Deck, TaskBoard, and Foundry, with subtle per-theme effects and optional sound via `theme-fx.js` (respects `prefers-reduced-motion` and the sound toggle; legacy `vscode-dark`, `black`, and `solarized` preferences stay supported). See [docs/theme-credits.md](docs/theme-credits.md).

> **日本語概要**: Python 3 標準ライブラリ＋素の HTML/JS/CSS＋`tmux` だけで動く、複数 AI CLI 並列運用向けの軽量 Web デッキです。操作例を試してから、セットアップの依頼文を手元のAIに渡せます。任意の同梱 TaskBoard（`taskboard.enabled`、デフォルト OFF）も利用できます。

## Advanced manual setup

Existing source-based services can continue to run `python3 -m roomdeck.server` from the repository root. The direct server defaults to **127.0.0.1:7690**. The managed launcher defaults to **127.0.0.1:7691** and supplies a dedicated room socket. Check the actual URL before opening it or configuring a proxy.

The direct server accepts `ROOMDECK_HOST`, `ROOMDECK_PORT`, `ROOMDECK_CONFIG`, `ROOMDECK_STATE` and `ROOMDECK_TMUX_SOCKET`. Keep the host on loopback. The direct server uses the default tmux socket unless you set a socket path. To start your own first room, use the same environment from the repository root:

```sh
python3 -m roomdeck.room open shell --role main --detach
python3 -m roomdeck.server
```

For a custom service that starts with the host, keep using your existing service manager. These are manual alternatives to the launcher. On WSL2, a systemd user unit requires systemd enabled in the distribution (`[boot]` with `systemd=true` in `/etc/wsl.conf`); applying that change requires a WSL restart. The managed launcher runs independently of systemd.

To run `roomdeck` persistently in the background, resolve absolute paths (`REPO_DIR`, `PYTHON_BIN="$(command -v python3)"`, and the user's full `PATH` including Homebrew / `~/.local/bin` / `~/.npm-global/bin`):

- **Linux / WSL2 (`systemd --user`)**:
  Create `~/.config/systemd/user/roomdeck.service` replacing placeholders with the real absolute paths and `PATH`:
  ```ini
  [Unit]
  Description=RoomDeck Web UI
  After=network.target

  [Service]
  Type=simple
  WorkingDirectory=<REPO_DIR>
  Environment=PATH=<USER_PATH>
  ExecStart=<PYTHON_BIN> -m roomdeck.server
  Restart=on-failure
  RestartSec=3

  [Install]
  WantedBy=default.target
  ```
  Enable and start: `systemctl --user daemon-reload && systemctl --user enable --now roomdeck.service` (for a headless host that must stay up after logout, enable lingering with `loginctl enable-linger "$USER"`).

- **macOS (`launchd`)**:
  Create `~/Library/LaunchAgents/com.roomdeck.server.plist` with `<key>ProgramArguments</key>` as an array (`[<PYTHON_BIN>, "-m", "roomdeck.server"]`), `<key>WorkingDirectory</key>` set to `<REPO_DIR>`, `<key>EnvironmentVariables</key>` setting `PATH` so Homebrew `tmux` and user CLIs are found (handles both Apple Silicon `/opt/homebrew/bin` and Intel `/usr/local/bin`), `<key>RunAtLoad</key><true/>`, and `<key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>`. Load with `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.roomdeck.server.plist`.

## Optional: Safe Remote Access (Phone / Tablet)

Configure this only when the user requests another device. The examples use the managed launcher port. Use the actual upstream port for a manual service.
- **Recommended**: Keep `roomdeck` bound strictly to `127.0.0.1:7691` and expose it only through an authenticated tunnel or HTTPS reverse proxy (e.g. `tailscale serve --bg 7691` — Tailscale Serve grants access to peers allowed by your tailnet ACL policy, and on Windows/WSL2 Tailscale must run inside the same WSL2 distro to reach WSL's `127.0.0.1:7691`).
- Add the proxy hostname and origin to `~/.config/roomdeck/config.json`:
  ```json
  "site": {
    "hosts": ["localhost", "127.0.0.1", "my-machine.tailnet.ts.net"],
    "origins": ["http://localhost:7691", "http://127.0.0.1:7691", "https://my-machine.tailnet.ts.net"],
    "devices": []
  }
  ```
- `site.devices`: `[]` allows direct loopback connections only (no `X-Forwarded-For` client allowlist). When behind a reverse proxy that strips/overwrites untrusted incoming `X-Forwarded-For` headers and enforces its own authentication (such as Tailscale Serve), set `"devices": null` to rely on the proxy's auth, or list allowed client IPs in `"devices"`. Configure the proxy to preserve the external Host and overwrite forwarded client information. Remote hosts with a device list require a matching forwarded address. Never trust `X-Forwarded-For` if direct clients can reach the server.
- **Single-user workstation only (no local auth)**: Even when bound to `127.0.0.1`, any local process running on the same machine can send keystrokes to any `tmux` session on the configured socket without authentication. Do **not** run `roomdeck` on shared or multi-user Linux hosts. The launcher isolates its rooms on a dedicated socket.
- **Never** bind `roomdeck` to `0.0.0.0` — it has no built-in login screen and grants interactive shell access.

> **セキュリティ注意**: `127.0.0.1` のみに待ち受けていても、同じ PC 上の別プロセスからは認証なしで対象ソケット上の全 `tmux` セッションへ入力できます。個人専用の端末（macOS / 個人用 Linux・WSL2）でお使いいただき、複数人で共有する Linux サーバーでは使用しないでください。起動スクリプトは専用ソケットを使用します。

## URL Modes

- `/?mobile=1` — Single-pane mobile layout with touch-friendly controls.
- `/?embed=1&room=<name>` — Sets the `embed-mode` class on the page focused on a specific tmux session (`<name>` must match `^[A-Za-z0-9_.-]{1,64}$`). It does not hide the sidebar; use `embed=room` for the frameless side-view embed.
- `/?embed=room&room=<name>&ref=<ref>` — Same-origin side-view embed for one life of a room (`ref` must match the live 12-hex room life ID; otherwise shows "This room was closed").
- `/?embed=remind` — Same-origin side-view embed showing the **Remind** queue (optionally filtered by `ask=<id>` or `room=<name>&ref=<ref>&action=<key>`).
- `/?w=<slot>` — Independent window layout slot in `localStorage`.
- `/board` — Bundled TaskBoard (ON on fresh launcher install; OFF when `taskboard.enabled` is missing/false; returns `404` when disabled).
- `/foundry` — Read-only Foundry overview (ON on fresh launcher install; OFF when `foundry.enabled` is missing/false; returns `404` when disabled).

---

## Development & Verification (Contributors Only)

Runtime requires only Python 3.10+ and `tmux`. Running the optional test suite additionally requires `pytest` and `node`:

```bash
for f in roomdeck/static/*.js; do node --check "$f"; done
python3 -m pytest tests/ -q
```

## License

[MIT](LICENSE)
