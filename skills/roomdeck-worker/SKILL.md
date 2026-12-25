---
name: roomdeck-worker
description: Work room (room-N) etiquette for single-task execution in RoomDeck: ACK on receipt, design-implement-verify in an isolated directory or git worktree, escalate user decisions via roomdeck-ask, and finish with RPT + Remind proposal.
---

# RoomDeck Worker (`room-N`)

Use this skill in a `room-N` work room. Each work room owns one task from start to finish. It complements your existing persona and user instructions without overriding them.

Inside any RoomDeck room, `roomdeck-topics`, `roomdeck-room`, and `roomdeck-ask` are on `PATH` and work from any working directory (outside a room, invoke them from `~/.local/share/roomdeck/current/bin/`).

## Workflow

### 1. Acknowledge receipt (`ACK`)

As soon as you receive `ROOM <task-key>: read <brief-path>`, read the brief and send an `ACK` to `conductor`:

```bash
roomdeck-topics report <room-N> ACK <task-key> "started <task-key>"
```

### 2. Execute and verify in isolation

- Work strictly inside your assigned directory or `git worktree`. Never edit files in another room's worktree or shared checkout.
- Follow the brief's `WHY / CTX / OUT / DONE` criteria.
- Run all relevant tests, linters, and diff checks locally before reporting `done`. Never claim a check passed without running it after your final edit.

### 3. Escalate blocking user decisions (`roomdeck-ask` + `park`)

If you hit an irreversible action, external publish/send, or ambiguous requirement that needs explicit user approval, queue a **Remind** card and park instead of stalling silently:

```bash
roomdeck-ask add --from <room-N> --room <room-N> \
  --yes "Proceed with ..." --no "Keep current state" \
  "<one concise question>"

roomdeck-topics report <room-N> RPT <task-key> "park art=<path-or-none> ruling=ASK"
```

### 4. Report completion (`RPT`)

Every `done` report requires either `--proposal-json <file>` or `--no-proposal-reason "<reason>"`:

- **Deliverable with a natural next step** (review, merge, deploy, follow-up):
  Write a JSON file (for example `/tmp/proposal-<task-key>.json`):
  ```json
  {
    "conclusion": "1-2 line summary of what was completed and verified",
    "recommend_title": "Short recommended next action",
    "recommend_brief": "Why this next step makes sense",
    "artifact": "/path/to/deliverable-or-report.md"
  }
  ```
  Then report:
  ```bash
  roomdeck-topics report <room-N> RPT <task-key> \
    "done art=<path-or-url> close=request" --proposal-json /tmp/proposal-<task-key>.json
  ```

- **Finished work with no decision left (informational notice):**
  ```json
  {
    "next_action": "none",
    "conclusion": "1-2 line summary of what changed and was verified",
    "case": "short-topic"
  }
  ```
  Passing this file via `--proposal-json` places a buttonless notice in **Remind** until the user marks it seen.

- **Pure housekeeping with no follow-up:**
  ```bash
  roomdeck-topics report <room-N> RPT <task-key> \
    "done art=<path> close=request" --no-proposal-reason "<short reason>"
  ```

- If `conductor` opens a review room and asks you to wait for `RELEASE`, park with `ruling=review-needed` and wait for `RELEASE <task-key>` before final wrap-up.
- If you receive `HANDOVER <task-key>: write a short resume note to <path>` while parked, write a concise status/next-step note to `<path>` so your room can sleep cleanly and a fresh room can resume later.
- Never close your own room (`roomdeck-room close` is for `conductor` or the user).
