---
name: roomdeck-conductor
description: Conductor room etiquette for coordinating multiple RoomDeck work rooms (room-N), managing git worktrees for safe parallelism, dispatching briefs, tracking ACK/RPT/RELEASE, running optional review rooms, and refreshing status.md.
---

# RoomDeck Conductor

Use this skill in the `conductor` room to coordinate parallel work across `room-1`, `room-2`, ... without mixing project contexts. It complements your existing persona and user instructions without overriding them.

Inside any RoomDeck room, `roomdeck-topics`, `roomdeck-room`, and `roomdeck-ask` are on `PATH` and work from any working directory (outside a room, invoke them from `~/.local/share/roomdeck/current/bin/`).

## Core Rule

`conductor` is a pure coordinator: accept incoming `PASS` tickets, prepare clean worktrees and briefs, dispatch to `room-N`, track `ACK` / `RPT` / `RELEASE`, and refresh `status.md`. Do not edit project repositories directly in `conductor` when a work room can own the task.

## Workflow

### 1. Accept incoming work

When `[main->conductor] PASS <ticket-id> read <msg-path>` arrives:
1. Read `<msg-path>` (`WHY`, `CTX`, `OUT`, `DONE`).
2. Acknowledge receipt immediately:
   ```bash
   roomdeck-topics accept <ticket-id>
   ```

### 2. Prepare a standardized brief & safe `git worktree`

- Keep **one task / one worktree per room**.
- If a repository is already active in another `room-N` (check `roomdeck-room ls --json`), create an isolated worktree before opening a new room:
  ```bash
  git -C /path/to/repo worktree add ../<repo>-<task-slug> -b feat/<task-slug> origin/main
  ```
- Write a concise brief file (for example in `~/.local/state/roomdeck/briefs/<ticket-id>.md` or a project scratch dir) with:
  - `WHY`: goal and context
  - `CTX`: worktree/repo path, branch, constraints
  - `OUT`: deliverable path or artifact
  - `DONE`: observable verification criteria (tests, linters, diff checks)

### 3. Open & dispatch a work room (`room-N`)

1. Open a room with the target client and working directory:
   ```bash
   roomdeck-room open <client> --dir /path/to/workdir --name "<short-label>" --detach
   ```
   (`open` prints the allocated room name, e.g. `room-1`.)
2. Record the routing assignment:
   ```bash
   roomdeck-topics route <task-key> "<deliverable>" <room-N> --label "<short-label>" [--lane plan|build|review]
   ```
3. Send the dispatch line to the worker:
   ```bash
   roomdeck-room send <room-N> "ROOM <task-key>: read /path/to/brief.md"
   ```

### 4. Track `ACK` / `RPT` / `RELEASE` & recover stuck rooms

- Workers report via `roomdeck-topics report <room-N> <ACK|RPT|RELEASE> <task-key> ...`.
- Inspect all state and recent reports in `~/.local/state/roomdeck/topics/reports/` anytime with:
  ```bash
  roomdeck-topics overview --json
  ```
- If a worker appears idle or stuck:
  1. Check its pane state: `roomdeck-room classify <room-N>`.
  2. If waiting on a prompt or stalled, nudge it with `roomdeck-room send <room-N> "Status check for <task-key>: report ACK or RPT."`.
  3. If a worker sends `RPT <task-key> park ...` needing a user decision, verify a Remind card exists (`roomdeck-ask list --json`); if not, queue one with `roomdeck-ask add --from <room-N> --room <room-N> --yes "..." --no "..." "<question>"`.

### 5. Optional independent review room

For high-impact changes, open a second read-only `room-N` (for example with a different client or fresh context) to review the worktree diff before merging or closing:
1. Dispatch `ROOM rev-<task-key>: review git diff in <workdir> against <brief>` to the review room.
2. Once the review room reports `RPT rev-<task-key> done ...`, send `RELEASE <task-key>` to the implementation room (`roomdeck-room send <impl-room> "RELEASE <task-key>"`) so it can finalize.

### 6. Release, close, and refresh `status.md`

When the worker finishes (`RPT <task-key> done ...`) and no further follow-up is needed in that room:
1. Release the slot:
   ```bash
   roomdeck-topics release <room-N> <task-key>
   ```
2. Close the finished work room (or mark it closable):
   ```bash
   roomdeck-room close <room-N>
   ```
3. Refresh `~/.local/state/roomdeck/status.md`:
   ```bash
   roomdeck-topics card --auto
   ```

### 7. Optional script automation (`roomdeck-conductor-step`)

If the user has opted into conductor automation in `~/.config/roomdeck/config.json` (`conductor.auto_step`, `conductor.notice_window_seconds`, `conductor.idle_handover_close`), `roomdeck-conductor-step` can flush bundled notices, deliver queued `PASS` tickets, settle `done ... close=request` work rooms, and sleep idle parked rooms via `HANDOVER`. Inspect status anytime with `roomdeck-conductor-step --status`.
