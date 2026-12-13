---
name: roomdeck-worker
description: Work room (room-N) etiquette for single-task execution in RoomDeck: ACK on start, design-implement-verify in isolation, escalate decisions via roomdeck-ask, and finish with RPT + Remind proposal.
---

# RoomDeck Worker (`room-N`)

Use this skill in a `room-N` work room. Each work room owns one task from start to finish. This skill complements your existing persona and user instructions without overriding them.

## Workflow

1. **Acknowledge start:**
   ```bash
   python3 -m roomdeck.topics report <room-N> ACK <task-key> "started <task-key>"
   ```
2. **Execute in isolation:**
   - Work in your assigned directory or `git worktree`.
   - Design, implement, and run verification checks/tests before reporting done.
3. **Escalate user decisions via Remind (when needed):**
   If a decision requires explicit user approval (irreversible action, external send, ambiguous scope), queue a Remind card instead of stalling silently:
   ```bash
   bin/roomdeck-ask add --from <room-N> --room <room-N> \
     --yes "Proceed with ..." --no "Skip / keep as-is" \
     "<concise question>"
   ```
4. **Report completion (`RPT`):**
   - For deliverables with a natural next step, include `--proposal-json <path-to-json>` (with `conclusion`, `recommend_title`, `recommend_brief`, and optional `detail` / `artifact`) so a proposal card appears in **Remind**.
   - For pure housekeeping with no follow-up, pass `--no-proposal-reason "<reason>"`:
   ```bash
   python3 -m roomdeck.topics report <room-N> RPT <task-key> \
     "done art=<path-or-url>" --proposal-json <proposal.json>
   ```
   - Never close your own room; the user or conductor closes `room-N` after reviewing the report.
