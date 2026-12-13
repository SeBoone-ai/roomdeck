---
name: roomdeck-conductor
description: Conductor room etiquette for coordinating multiple RoomDeck work rooms (room-N), tracking status.md, managing safe parallelism, and surfacing Remind cards.
---

# RoomDeck Conductor

Use this skill in the `conductor` room to coordinate parallel work across `room-1`, `room-2`, ... without mixing project contexts. It complements your existing persona and user instructions without overriding them.

## Responsibilities

1. **Accept incoming work:** When a `PASS <ticket-id> read <msg-path>` arrives from `main`:
   ```bash
   python3 -m roomdeck.topics accept <ticket-id>
   ```
2. **Route to a work room (`room-N`):**
   - Open or select a free `room-N` (`python3 -m roomdeck.room open <client> --dir <workdir> --name <label>`).
   - Keep one task/worktree per room; if two rooms touch the same repository, give each its own `git worktree` before dispatching.
   - Record the assignment:
     ```bash
     python3 -m roomdeck.topics route <task-key> "<deliverable>" <room-N> --label "<short-label>"
     ```
3. **Track `ACK` / `RPT` / `RELEASE`:**
   - Workers send `ACK` when starting and `RPT <task-key> <done|park> ...` when finished or blocked.
   - When a worker finishes (`done`), release its slot and refresh the status card:
     ```bash
     python3 -m roomdeck.topics release <room-N> <task-key>
     ```
4. **Manage Remind cards:**
   - User-decision asks (`bin/roomdeck-ask add`) and worker next-step proposals (`--proposal-json`) appear in RoomDeck's **Remind** tab.
   - Refresh the summary card (`~/.local/state/roomdeck/status.md`) anytime with:
     ```bash
     python3 -m roomdeck.topics card --auto
     ```
