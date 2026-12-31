# Conductor Mode Setup Guide (Talk -> Conductor -> Project Room -> Worker)

RoomDeck can run as a single-room deck (`--simple`). By default on fresh launcher installs (`stack.mode: "full"`), RoomDeck splits work across four roles so your front-desk conversation stays clean while running parallel coding, research, or review tasks:

- **`main` (Talk)**: Front desk with the user. Discusses goals, renders one-click choices, reviews **Remind** cards, and hands off concrete tasks via `roomdeck-topics direct-pass`.
- **`conductor`**: Pure coordinator. Accepts `PASS` tickets, prepares isolated `git worktree` checkouts and briefs, opens `room-N` workers, tracks `ACK` / `RPT` / `RELEASE`, and keeps `status.md` up to date.
- **`pj-<12hex>` (Project Room)**: Lasting room for one TaskBoard project. Owns the project's `handoff.md`, `inbox.jsonl`, worker requests, and routine worker questions (escalating user decisions to Remind).
- **`room-1`, `room-2`, ... (Workers)**: Single-task owners. Execute and verify in isolation, escalate blocking user decisions to **Remind** via `roomdeck-ask`, and finish with `roomdeck-topics report ... RPT ... --proposal-json`.

## 1. Stack Modes & Bootstrap

A fresh `sh launch.sh` writes an explicit `~/.config/roomdeck/config.json` with `stack.mode: "full"` (opens `main` and `conductor`, enables TaskBoard, Foundry, project rooms, and conductor maintenance). Existing v0.5.0 installs keep their previous behaviour until you run `sh launch.sh --full`.

- **Fresh full stack (default on Linux/WSL2; macOS unverified)**: `sh launch.sh` (Windows: `.\launch.ps1`)
- **Single-room simple mode**: `sh launch.sh --simple` (Windows: `.\launch.ps1 -Simple`)
- **Upgrade existing config (keeps explicit `false` values, saves a backup)**: `sh launch.sh --full` (Windows: `.\launch.ps1 -Full`)
- **Legacy opt-in pair without changing config**: `sh launch.sh --conductor` (Windows: `.\launch.ps1 -Conductor`)

`--full`, `--simple`, and `--conductor` cannot be combined. Roll back to v0.5.0 safely after running `roomdeck-project rest --all` (which closes `pj-...` rooms and moves open worker questions to Remind).

You can also open `conductor` manually at any time:
```sh
~/.local/share/roomdeck/current/bin/roomdeck-room open claude --role conductor --detach
```

## 2. Skills & CLI Wrappers Across AI Harnesses

`install.py` automatically installs the four bundled skills without overwriting existing files:
- `roomdeck-talk` -> `~/.agents/skills/roomdeck-talk/SKILL.md` (and `~/.claude/skills/...` when `~/.claude` exists)
- `roomdeck-conductor` -> `~/.agents/skills/roomdeck-conductor/SKILL.md`
- `roomdeck-project` -> `~/.agents/skills/roomdeck-project/SKILL.md`
- `roomdeck-worker` -> `~/.agents/skills/roomdeck-worker/SKILL.md`

Set `ROOMDECK_SKIP_SKILLS=1` before running `launch.sh` if you prefer to manage skill files yourself.

### Per-harness notes
- **Claude Code**: Reads `~/.claude/skills/` and `CLAUDE.md` automatically. In full mode, RoomDeck returns a short role card from the existing `SessionStart` hook without editing user files.
- **Codex CLI (GPT)**: Reads `~/.agents/skills/` and `AGENTS.md` automatically. In full mode, RoomDeck returns the same role card via `SessionStart`.
- **Antigravity CLI (`agy`)**: Reads `.agents/` only from the working directory up to the repository root, and `~/.gemini/config/` globally (it does **not** rely on `~/.agents/skills/`). In full mode, RoomDeck passes `--prompt-interactive "Read <card>, then wait."` when opening a room, which uses one short turn of your quota.

### Any-cwd CLI wrappers

Inside any room launched by RoomDeck, `roomdeck-topics`, `roomdeck-room`, `roomdeck-ask`, `roomdeck-board`, `roomdeck-project`, and `roomdeck-conductor-step` are on `PATH` and work from any project or worktree directory. Outside a RoomDeck room, invoke them directly from `~/.local/share/roomdeck/current/bin/` (or `<repo>/bin/`).

| Command | Purpose |
|---|---|
| `roomdeck-topics direct-pass --why ... --ctx ... --out ... --done ...` | Hand off a task from `main` to `conductor` |
| `roomdeck-topics overview [--json]` | Inspect active jobs, rooms, Remind items, and recent reports |
| `roomdeck-topics accept <ticket-id>` | Accept an incoming `PASS` ticket in `conductor` |
| `roomdeck-topics route <task-key> "<out>" <room-N> --label "<label>" [--lane plan\|build\|review]` | Assign a task to a worker room and optional Foundry Live lane |
| `roomdeck-topics report <room-N> <ACK\|RPT\|RELEASE> <task-key> "<summary>"` | Send worker lifecycle reports (`--proposal-json` or `--no-proposal-reason` required on `done RPT`) |
| `roomdeck-topics release <room-N> <task-key>` | Release a worker room after completion |
| `roomdeck-topics card --auto` | Refresh `~/.local/state/roomdeck/status.md` |
| `roomdeck-room open <client> --dir <dir> --name "<label>" --detach` | Open a new `room-N` (or `--role main\|conductor\|watch`) |
| `roomdeck-room send <room-N> "<line>"` | Send a line (and Enter) to another room |
| `roomdeck-room ls [--json]` / `classify <room-N>` / `close <room-N>` | List, inspect, or close rooms |
| `roomdeck-ask add --from <room-N> --room <room-N> --yes "..." --no "..." "<q>"` | Queue a Remind decision card (`--kind notice` for an informational notice; `--source-task-id` links to TaskBoard) |
| `roomdeck-board ...` | Manage the bundled TaskBoard (requires `"taskboard": {"enabled": true}`; see [docs/taskboard.md](taskboard.md)) |
| `roomdeck-project <ls\|wake\|rest\|assign\|finish\|request-worker\|answer\|escalate>` | Manage lasting `pj-...` project rooms (requires both `taskboard.enabled` and `project_rooms.enabled`) |
| `roomdeck-conductor-step [--once] [--force] [--dry-run] [--status] [--json]` | Run one conductor maintenance pass (notice flush, PASS drain, done settle, orphan & idle handover close) |

## 3. Optional `CLAUDE.md` / `AGENTS.md` Snippet

In full mode, RoomDeck already delivers role cards automatically without modifying your personal files. If you want the same rules in simple mode or outside RoomDeck, you can optionally add this snippet to your global `~/.claude/CLAUDE.md` or `~/.codex/AGENTS.md`:

```markdown
## RoomDeck Conductor Mode
- In `main` (Talk), follow the `roomdeck-talk` skill: keep replies concise, use native question tools for choices, check progress with `roomdeck-topics overview`, and hand off multi-step execution via `roomdeck-topics direct-pass`.
- In `conductor`, follow the `roomdeck-conductor` skill: accept `PASS` tickets (`roomdeck-topics accept`), isolate parallel repo work with `git worktree`, dispatch via `roomdeck-room open` + `roomdeck-topics route` + `roomdeck-room send`, track `ACK`/`RPT`/`RELEASE`, and refresh `status.md` (`roomdeck-topics card --auto`).
- In `room-N` workers, follow the `roomdeck-worker` skill: send `ACK` on receipt, work and verify in isolation, escalate blocking user decisions via `roomdeck-ask add`, and finish with `roomdeck-topics report <room-N> RPT <task-key> "done art=..." --proposal-json <file>` (or `--no-proposal-reason`). Never close your own room.
```

## 4. Conductor Automation (ON on Fresh Install; OFF When Keys Are Missing)

Fresh `sh launch.sh` installs write the automation keys below into `~/.config/roomdeck/config.json` automatically. Upgrades from v0.5.0, `--simple` configs, and direct `python3 -m roomdeck.server` runs keep missing keys **OFF** until you run `sh launch.sh --full` or add them to `~/.config/roomdeck/config.json`:

```json
{
  "conductor": {
    "auto_step": true,
    "notice_window_seconds": 180,
    "orphan_idle_seconds": 1800,
    "idle_handover_close": {
      "enabled": true,
      "idle_minutes": 30,
      "answer_minutes": 15
    }
  }
}
```

- **`conductor.notice_window_seconds`** (default `0`, recommended `180`): Bundles routine non-urgent `ACK` / `RPT` / `RELEASE` notices to `conductor` for up to 3 minutes. Urgent notices (`ruling=ASK`, `ASK:`, `ALERT:`, `PASS`, `STALL`) bypass the window immediately. The RoomDeck server flushes due notices automatically every 15 seconds whenever this setting is non-zero.
- **`conductor.auto_step`** (default `false`): Enables automatic maintenance passes (run every 15 seconds by the RoomDeck server, or manually via `roomdeck-conductor-step --once` / `--dry-run`) to flush due notices, deliver open `PASS` tickets when conductor input is free, settle completed `done ... close=request` work rooms, and reap orphaned idle **conductor-managed** work rooms (only rooms whose `@room_parent` is `conductor`; rooms opened manually from the UI or Tasks screen are never reaped, even when reusing a previously routed room name).
- **`conductor.idle_handover_close`** (default `false`): Runs automatically inside the server maintenance loop (with or without `auto_step`). When a parked work room (`RPT <task-key> park ... close=keep`) stays quiet for `idle_minutes` (default `30`), checks live Claude/agy transcripts for active cron/timer jobs before acting; if no active timer is found, requests a short `HANDOVER` resume note to `~/.local/state/roomdeck/topics/handovers/<task-key>.md`, closes the tmux room cleanly (falling back to an automatic handover summary if unanswered after `answer_minutes`), marks the job `state="hold"` in `status.md` and `roomdeck-topics overview`, and notifies `conductor`. Resume later in any fresh work room with `roomdeck-topics route <task-key> ... <room-N>`.
- **Instant kill switches**: Touch `~/.local/state/roomdeck/conductor-step.disabled` or `~/.local/state/roomdeck/idle-handover-close.disabled` to pause automation immediately without editing `config.json`.

## 5. Informational Notices Without Yes/No Buttons

When finished work has no decision left for the user, pass a notice JSON to `roomdeck-topics report ... --proposal-json`:

```json
{
  "next_action": "none",
  "conclusion": "Updated the documentation and verified all tests pass.",
  "case": "docs"
}
```

RoomDeck places it in the **Notices** section of the **Remind** tab without Yes/No buttons, keeping it visible until you click **Mark as seen**. The latest 10 dismissed notices are preserved in `~/.local/state/roomdeck/seen-notices.json` and viewable via the history toggle inside the **Remind** tab.
