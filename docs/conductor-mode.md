# Conductor Mode Setup Guide (Talk -> Conductor -> Worker)

RoomDeck works out of the box as a single-room deck (`main`). When you want to keep your front-desk conversation clean while running parallel coding, research, or review tasks, enable **Conductor Mode**:

- **`main` (Talk)**: Front desk with the user. Discusses goals, renders one-click choices, reviews **Remind** cards, and hands off concrete tasks via `roomdeck-topics direct-pass`.
- **`conductor`**: Pure coordinator. Accepts `PASS` tickets, prepares isolated `git worktree` checkouts and briefs, opens `room-N` workers, tracks `ACK` / `RPT` / `RELEASE`, and keeps `status.md` up to date.
- **`room-1`, `room-2`, ... (Workers)**: Single-task owners. Execute and verify in isolation, escalate blocking user decisions to **Remind** via `roomdeck-ask`, and finish with `roomdeck-topics report ... RPT ... --proposal-json`.

## 1. Opt-in Bootstrap

Default `sh launch.sh` keeps single-room startup unchanged. To start RoomDeck with both `main` and `conductor` rooms open:

- **macOS, Linux, or inside WSL2**:
  ```sh
  sh launch.sh --conductor
  ```
  Pass `--client claude`, `--client codex`, or `--client agy` to choose a specific installed CLI (otherwise the launcher picks the first available AI client, falling back to `shell`).
- **Windows PowerShell (with default WSL2 distro)**:
  ```powershell
  .\launch.ps1 -Conductor
  ```

You can also open `conductor` manually at any time:
```sh
~/.local/share/roomdeck/current/bin/roomdeck-room open claude --role conductor --detach
```

## 2. Skills & CLI Wrappers Across AI Harnesses

`install.py` automatically installs the three bundled skills without overwriting existing files:
- `roomdeck-talk` -> `~/.agents/skills/roomdeck-talk/SKILL.md` (and `~/.claude/skills/...` when `~/.claude` exists)
- `roomdeck-conductor` -> `~/.agents/skills/roomdeck-conductor/SKILL.md`
- `roomdeck-worker` -> `~/.agents/skills/roomdeck-worker/SKILL.md`

Set `ROOMDECK_SKIP_SKILLS=1` before running `launch.sh` if you prefer to manage skill files yourself.

### Per-harness notes
- **Claude Code**: Reads `~/.claude/skills/` and `CLAUDE.md` automatically.
- **Codex CLI (GPT)**: Reads `~/.agents/skills/` and `AGENTS.md` automatically.
- **Antigravity CLI**: Reads `~/.agents/skills/` and `AGENTS.md` automatically.

### Any-cwd CLI wrappers

Inside any room launched by RoomDeck, `roomdeck-topics`, `roomdeck-room`, and `roomdeck-ask` are on `PATH` and work from any project or worktree directory. Outside a RoomDeck room, invoke them directly from `~/.local/share/roomdeck/current/bin/` (or `<repo>/bin/`).

| Command | Purpose |
|---|---|
| `roomdeck-topics direct-pass --why ... --ctx ... --out ... --done ...` | Hand off a task from `main` to `conductor` |
| `roomdeck-topics overview [--json]` | Inspect active jobs, rooms, Remind items, and recent reports |
| `roomdeck-topics accept <ticket-id>` | Accept an incoming `PASS` ticket in `conductor` |
| `roomdeck-topics route <task-key> "<out>" <room-N> --label "<label>"` | Assign a task to a worker room |
| `roomdeck-topics report <room-N> <ACK\|RPT\|RELEASE> <task-key> "<summary>"` | Send worker lifecycle reports (`--proposal-json` or `--no-proposal-reason` required on `done RPT`) |
| `roomdeck-topics release <room-N> <task-key>` | Release a worker room after completion |
| `roomdeck-topics card --auto` | Refresh `~/.local/state/roomdeck/status.md` |
| `roomdeck-room open <client> --dir <dir> --name "<label>" --detach` | Open a new `room-N` (or `--role main\|conductor\|watch`) |
| `roomdeck-room send <room-N> "<line>"` | Send a line (and Enter) to another room |
| `roomdeck-room ls [--json]` / `classify <room-N>` / `close <room-N>` | List, inspect, or close rooms |
| `roomdeck-ask add --from <room-N> --room <room-N> --yes "..." --no "..." "<q>"` | Queue a Remind decision card |

## 3. Copy-Paste `CLAUDE.md` / `AGENTS.md` Snippet

Add this snippet to your global `~/.claude/CLAUDE.md` or `~/.codex/AGENTS.md` (or a project's `AGENTS.md`) so every room follows the split workflow automatically:

```markdown
## RoomDeck Conductor Mode
- In `main` (Talk), follow the `roomdeck-talk` skill: keep replies concise, use native question tools for choices, check progress with `roomdeck-topics overview`, and hand off multi-step execution via `roomdeck-topics direct-pass`.
- In `conductor`, follow the `roomdeck-conductor` skill: accept `PASS` tickets (`roomdeck-topics accept`), isolate parallel repo work with `git worktree`, dispatch via `roomdeck-room open` + `roomdeck-topics route` + `roomdeck-room send`, track `ACK`/`RPT`/`RELEASE`, and refresh `status.md` (`roomdeck-topics card --auto`).
- In `room-N` workers, follow the `roomdeck-worker` skill: send `ACK` on receipt, work and verify in isolation, escalate blocking user decisions via `roomdeck-ask add`, and finish with `roomdeck-topics report <room-N> RPT <task-key> "done art=..." --proposal-json <file>` (or `--no-proposal-reason`). Never close your own room.
```
