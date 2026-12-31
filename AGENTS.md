# AGENTS.md — RoomDeck Architecture & Invariants

## Set up RoomDeck for a user

Treat a repository URL plus “使えるようにして” (or “Set it up for me”) as a request to install, launch, verify and open RoomDeck on the same computer. Carry out routine work with the current user's permissions. Ask the user to act only when the OS requires elevation, a reboot or interactive account setup. Leave cloud AI installation, sign-in and remote access for a separate request.

### Choose the source once

- **ZIP supplied, even alongside the GitHub URL or an older clone:** extract the supplied ZIP into a fresh directory. Work from its `roomdeck/` root containing this file and `launch.sh`. The URL identifies the project. Skip cloning, pulling and downloading main. If extraction fails, report that ZIP error and retain the current installation.
- **Extracted folder or checkout already selected:** use that exact tree, including local edits. If the agent is already in the candidate root, a URL in the prompt does not change the source.
- **URL alone with no supplied local source:** use the revision available at the requested URL. For the public repository, clone into a fresh directory with `git clone https://github.com/SeBoone-ai/roomdeck.git roomdeck` or extract its source ZIP when Git is unavailable. Follow the instructions shipped in that revision. While this candidate is unpublished, the public URL alone cannot supply the candidate launcher.

### Select the execution environment

On macOS or Linux, run `uname -s`; on Linux read `/etc/os-release` for the package manager. Inside WSL2, work in that Linux distribution. From Windows PowerShell, run `wsl.exe --status` and `wsl.exe --list --verbose` to distinguish these cases:

- **User distribution already at version 2:** use the current default if suitable. Otherwise use the installed user distribution by name. From the source directory, `wsl.exe -d Debian --exec sh ./launch.sh` launches in Debian, for example. Substitute the detected name for Debian in all checks and commands. Leave the user's default distribution and internal application distributions alone.
- **WSL installed, no user distribution:** run `wsl.exe --list --online`, then `wsl.exe --install -d Ubuntu` when Ubuntu is available. If there is only a WSL1 user distribution, install a separate available Ubuntu or Debian distribution using its listed name. Preserve the existing WSL1 environment. Check the new distribution with `wsl.exe -l -v`; if necessary, use `wsl.exe --set-version <new-distro> 2` on that newly installed distribution.
- **WSL platform missing on supported Windows:** prepare `wsl --install -d Ubuntu` in an elevated PowerShell. Let the user approve the OS elevation and any required restart. Launch the new distribution with `wsl.exe -d Ubuntu`; let the user create their Linux account when prompted. After the interruption, resume from the same supplied source and recheck `wsl.exe -l -v`. If Windows lacks the WSL command itself, use the Microsoft manual feature-enable and kernel installation procedure for the detected build. [Manual WSL installation](https://learn.microsoft.com/en-us/windows/wsl/install-manual) · [Microsoft WSL installation](https://learn.microsoft.com/en-us/windows/wsl/install)

Run the remaining checks inside the chosen OS. For example, from Windows use `wsl.exe -d Debian --exec python3 --version` and `wsl.exe -d Debian --exec tmux -V`.

### Resolve missing prerequisites

Check `python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))'` and `tmux -V` (3.2 or newer). Reuse installed tools first. If a suitable versioned interpreter already exists (for example `python3.11`), use `ROOMDECK_PYTHON="$(command -v python3.11)" sh launch.sh`. For a user-owned Homebrew installation, put its bin directory on PATH; on macOS also check `/opt/homebrew/bin/brew` and `/usr/local/bin/brew`.

Install only the missing packages. The commands below show both. Run an available user-owned package manager directly. For example, an existing user-owned Homebrew can install either prerequisite on Linux as well. If a system install requires administrator rights, prepare the specific command for elevation; resume setup as the user's ordinary account afterwards.

| Detected package manager | Install command |
|---|---|
| Homebrew (macOS or Linux) | `brew install python tmux` |
| APT (Debian, Ubuntu, including WSL2) | `apt-get update` then `apt-get install -y python3 tmux` |
| DNF (Fedora, RHEL family) | `dnf install -y python3 tmux` |
| Pacman (Arch) | `pacman -S --needed python tmux` on an up-to-date system |
| Zypper (openSUSE) | `zypper install -y python3 tmux` |

For example, on Ubuntu with only tmux missing and root permission required, the elevation step is `sudo apt-get install -y tmux`. If a distribution's default Python is too old, check for a newer versioned package first (e.g. `dnf info python3.11`, then `dnf install python3.11` where available) and select that interpreter with `ROOMDECK_PYTHON`. On macOS with missing tools and no Homebrew, use the official installer, `/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"`. Handle OS authorization if prompted, then install the missing formula as the ordinary user. Recheck the actual Python version and tmux binary before launching. [Homebrew installation](https://brew.sh/) · [tmux installation](https://github.com/tmux/tmux/wiki/Installing)

### Launch and verify from the selected source

- Run `sh launch.sh` in the chosen POSIX environment (fresh installs default to `stack.mode: "full"`; pass `--simple` for single-room mode, `--full` to upgrade an existing config safely, or `--conductor` to open `main` + `conductor` without modifying config; see [docs/conductor-mode.md](docs/conductor-mode.md)). On Windows with a default WSL2 user distro, `.\launch.ps1` (or `-Simple`, `-Full`, `-Conductor`) does this from PowerShell. If local script policy blocks the PowerShell script, use the named-distro command above. Keep any selected interpreter and PATH settings for subsequent launches. During setup, `install.py` also copies the four bundled RoomDeck etiquette skills (`skills/roomdeck-{talk,conductor,project,worker}/SKILL.md`) into `~/.agents/skills/` (and `~/.claude/skills/` when `~/.claude` exists) without overwriting any existing user files.
- Open the printed loopback URL on the user's computer, using the Windows browser for a Windows user. Verify the actual RoomDeck page. If the launcher reports an occupied port, leave the listener alone and retry with a free managed port (e.g. `ROOMDECK_PORT=7692 sh launch.sh`). Report the working URL and relaunch command. The direct server retains its native default of 7690.
- A fresh managed launch opens the Tasks screen. Confirm that installed AI clients appear, or that “Set up an AI” is available. The public demo in `roomdeck/static/try.html` works directly from a file. On the Tasks screen, Codex and Claude Code can receive a draft by terminal paste after the user confirms the AI is ready. Press Enter to submit. Custom clients open their terminal. Let the user sign in, approve folder access and submit their own first real request. Verify an actual provider reply before reporting AI setup complete. If provider access is unavailable, report exactly which checks passed.
- For a separate terminal diagnostic, use “Open terminal view”, then a new Shell room. Run `printf 'Room%s\n' Deck` and check for the distinct output line. Preserve ongoing work. This verifies local transport only.


## Architecture Map

| File | Responsibility |
|---|---|
| `install.py`, `launch.sh`, `launch.ps1` | Per-user install, update, non-destructive skill wiring, readiness and detached web server lifecycle |
| `roomdeck/room.py`, `bin/roomdeck-room` | `tmux` session lifecycle (`open`, `ls`, `attach`, `classify`, `send`, `close`, `mark-closed`), hook/log-driven state classification, permission mode flags, config loading |
| `roomdeck/hooks.py`, `bin/deck-hook` | Startup hook injection (`claude --settings`, `codex -c hooks.*`) and per-room `PermissionRequest`/`Stop` state |
| `roomdeck/chat.py`, `roomdeck/chatlog/` | Log-driven chat parser (`agy`, `claude`, `codex`; `agy` open conversations use `presence/` locks only), sanitized local Markdown/HTML viewer, image serving |
| `roomdeck/topics.py`, `roomdeck/ask_store.py`, `bin/roomdeck-topics`, `bin/roomdeck-ask` | Generic `main` → `conductor` → `room-N` routing (`PASS`/`PEND`/`ACK`/`RPT`/`RELEASE`), report/resume path guards, `overview`, `status.md`, and Remind queue (`asks.json` plus latest-10 `seen-notices.json` history) |
| `roomdeck/board/`, `bin/roomdeck-board`, `docs/taskboard.md` | Bundled local TaskBoard (ON on fresh launcher install; OFF when `taskboard.enabled` is missing/false), SQLite WAL store (`user_version=1`, `0700`/`0600`), strict read-only `reader.py`, single `links.py` resolver, `metrics.py`, `artifacts.py`, live row states, and `/api/board/*` handlers |
| `roomdeck/project_rooms.py`, `bin/roomdeck-project`, `roomdeck/roles/` | Lasting project rooms (`pj-...`), wake/rest/handoff/inbox coordination, question routing, and short per-role cards (`talk.md`, `conductor.md`, `project.md`, `worker.md`) |
| `roomdeck/foundry.py`, `roomdeck/foundry_flow.py`, `roomdeck/static/foundry.*`, `docs/foundry.md` | Read-only Foundry overview (ON on fresh launcher install; OFF when `foundry.enabled` is missing/false), shared 10-rule `flow` classifier, allowlisted `GET /api/foundry` payload with 2 s cache, and Live/Kanban UI with `ref`-guarded side-view embeds |
| `roomdeck/conductor_notices.py`, `roomdeck/conductor_step.py`, `roomdeck/idle_handover.py`, `bin/roomdeck-conductor-step` | Conductor automation (ON on fresh launcher install; OFF when keys are missing): 3-minute notice batching, routine script passes (PASS drain, done settle, orphan cleanup), and idle parked-room handover/auto-close with live transcript timer detection |
| `roomdeck/server.py` | Stdlib `DeckHTTPServer` (`ThreadingHTTPServer`), chat & terminal SSE streaming, safe `/api/submit` & `/api/chat/respond` (`verify_dialog_command`), `/api/asks*`, `/api/board/*`, `/api/foundry`, `/api/drop`, `/api/dirs`, host/origin checks |
| `roomdeck/static/` | Chat-first UI (`chat.js`, `deck.js`, `index.html`, `deck.css`, `room-shared.css`, `room-ui.js`, `display.js`), TaskBoard schedule UI (`board.html`, `board.js`, `board.css`), Foundry Live/Kanban UI (`foundry.html`, `foundry.js`, `foundry-live.js`, `foundry-side.js`, `foundry.css`), 20 3-tier color themes & effects (`themes.js`, `theme-fx.js`), `tasks.html`, `try.html` |
| `skills/roomdeck-{talk,conductor,project,worker}/SKILL.md` | Bundled non-destructive etiquette skills for Talk, Conductor, Project Room, and Work rooms |
| `tests/` | Unit and integration tests (`test_room.py`, `test_server.py`, `test_install.py`, `test_board.py`, `test_v040_guards.py`, `test_themes_and_agy_band.py`, etc.) |

## Safe Extension Points

- **CLI clients & toolbar shortcuts**: Configured in `~/.config/roomdeck/config.json` (`rooms.clients`, `commands`) without modifying source code.
- **Bundled TaskBoard**: Enable via `"taskboard": {"enabled": true}` in `~/.config/roomdeck/config.json`.
- **Custom themes**: Add entries to `THEMES` in `roomdeck/static/themes.js` following the existing palette shape (16 ANSI colors + optional light-mode UI tokens).
- **Client screen classifiers**: Extend `classify_client()` in `roomdeck/room.py` for new CLI TUIs.
- **Usage widget**: Point `config.json`'s `"usage_url"` to a local `http://127.0.0.1:<port>/...` endpoint returning `{"agents": [{"label", "ok", "stale", "windows": [{"win", "pct", "reset"}]}]}`.

## Security Invariants (Strict)

1. **Loopback bind by default**: `server.py` defaults to `HOST = "127.0.0.1"`. Never default to `0.0.0.0` or disable `Host` / `Origin` checks.
2. **No unauthenticated public exposure**: RoomDeck executes interactive shells and `tmux` commands. Remote access must go through an authenticated tunnel or reverse proxy (e.g. Tailscale Serve) with explicit `site.hosts` and `site.origins`.
3. **Strict input validation**:
- **Room name validation**: Room names must match `ROOM_RE` (`main|conductor|watch|room-[1-9][0-9]?|pj-[0-9a-f]{12}`) or `SESSION_RE` (`^[A-Za-z0-9_.-]{1,64}$`) before reaching `tmux`.
   - Keys sent to `/api/keys` must be in the `KEYS` allowlist.
   - `/api/dirs` must resolve within `Path.home()`.
   - `/api/drop` must strip directory components (`Path(name).name`), validate image headers when `image=1`, and write with `0o600` inside `0o700` per-drop directories.
   - `/static/*` must match `[a-z0-9-]+\.(html|css|js|png)`.
   - `/board` serves with a strict same-origin `Content-Security-Policy`; TaskBoard text renders via `textContent` only and accepts only `http://` / `https://` URLs.
4. **Zero external runtime dependencies**: Keep `roomdeck/` 100% Python 3 stdlib + Vanilla JS/CSS + `tmux`.
