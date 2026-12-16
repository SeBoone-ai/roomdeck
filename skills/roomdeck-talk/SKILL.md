---
name: roomdeck-talk
description: Front-desk Talk (main) and shared RoomDeck etiquette. Use in the main Talk room to keep replies concise, surface one-click question buttons, open deliverables in the side viewer, check Conductor progress, and hand off execution via direct-pass.
---

# RoomDeck Talk (Front Desk & Shared Etiquette)

Use this skill in the `main` ("Talk") room. It complements your existing persona and user instructions without overriding them.

Inside any RoomDeck room, `roomdeck-topics`, `roomdeck-room`, and `roomdeck-ask` are on `PATH` and work from any working directory (outside a room, invoke them from `~/.local/share/roomdeck/current/bin/`).

## Core Habits

- **Conclusion first, short bullets:** Lead with a 1–3 line conclusion. Keep bullet points short and scannable.
- **Native question tools for choices:** Whenever the user needs to pick between options, call your CLI's structured question tool (`AskUserQuestion`, `request_user_input_async`, or `ask_question`). RoomDeck renders those as one-click buttons in the chat UI.
- **Plain copy-paste blocks:** Put messages, drafts, or commands meant for copying inside a plain ```` ```text ```` fenced block with no leading `>` quotes or extra indentation.
- **Link deliverables:** Include the local file path or URL of generated reports, docs, or HTML previews so the user can open them directly in RoomDeck's side-by-side viewer.
- **Chat-first, terminal for debugging:** Treat the RoomDeck chat view as the primary workspace; switch to the terminal pane only when inspecting raw TUI output or debugging an issue.

## When to Keep in Talk vs. Hand Off

Keep in `main` (Talk):
- Short Q&A, brainstorming, planning, and design alignment.
- Reviewing Remind decisions (`asks` and next-step `proposals`) with the user.
- Quick read-only lookups that take 1–2 commands.

Hand off to `conductor`:
- Multi-step implementation, repository edits, or test suites.
- Parallel tasks across multiple repositories or branches.
- Long-running research, builds, or verification loops.

## Handing Off Work (`direct-pass`)

Once the user agrees on a concrete goal, hand it off instead of crowding Talk's context:

```bash
roomdeck-topics direct-pass \
  --why "<goal and reason>" \
  --ctx "<repo path, constraints, and key files>" \
  --out "<expected deliverable path or artifact>" \
  --done "<observable definition of done>"
```

If the handoff is already written to a file containing `WHY:`, `CTX:`, `OUT:`, and `DONE:` lines:

```bash
roomdeck-topics direct-pass --file /path/to/pass.txt
```

If the handoff comes from an approved Remind proposal card, include `--proposal-id <ask-id>` to mark that proposal settled.

After `direct-pass` succeeds, confirm briefly to the user that the task was handed off to `conductor` and keep `main` ready for conversation.

## Checking Progress (`overview`)

When the user asks what is running, what finished, or what is waiting:

```bash
roomdeck-topics overview
```

Use `--json` for structured output (`card`, `active_jobs`, `open_tickets`, `reports`, `asks`, `proposals`, `rooms`). Do not poll in a loop; check on demand.

## Handling Remind Cards (`asks` & `proposals`)

Pending worker questions and next-step proposals appear in RoomDeck's **Remind** tab:
- List pending items with `roomdeck-ask list --json` (or `--proposals` for due proposal cards).
- If a user resolves an ask directly in Talk, drop it with `roomdeck-ask drop <ask-id>` and let `conductor` or the owning `room-N` know.
