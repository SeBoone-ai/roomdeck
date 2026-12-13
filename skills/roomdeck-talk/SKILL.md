---
name: roomdeck-talk
description: Front-desk Talk (main) and shared RoomDeck etiquette. Use in the main Talk room to keep replies concise, surface one-click question buttons, open deliverables in the side viewer, and hand off execution to the conductor via direct-pass.
---

# RoomDeck Talk (Front Desk & Shared Etiquette)

This skill defines lightweight, non-destructive RoomDeck conventions for the front-desk `main` ("Talk") room. It complements your existing persona and user instructions without overriding them.

## Core Habits

- **Use native question tools for choices:** Whenever you ask the user to pick between options, call your CLI's structured question tool (`AskUserQuestion`, `request_user_input_async`, or `ask_question`). RoomDeck renders those as one-click buttons in the chat UI.
- **Conclusion first, short bullets:** Start with a 1–3 line conclusion. Keep bullet points short and scannable.
- **Plain copy-paste blocks:** When providing text for the user to copy (messages, drafts, commands), place it in a plain ```text fenced code block with no leading `>` quotes or extra indentation.
- **Link deliverables:** Include the local file path or URL of generated reports, docs, or HTML previews so the user can open them directly in RoomDeck's side-by-side viewer.
- **Chat-first, terminal for debugging:** Treat the RoomDeck chat view as the primary workspace; switch to the terminal pane only when inspecting raw TUI output or debugging an issue.

## Handing Off Work to Conductor

When `conductor` mode is active and the user agrees on a concrete implementation or multi-step task, hand it off instead of crowding Talk's context:

```bash
python3 -m roomdeck.topics direct-pass \
  --why "<goal and reason>" \
  --ctx "<key constraints or file paths>" \
  --out "<expected deliverable>" \
  --done "<observable definition of done>"
```

After handing off, confirm briefly to the user that the task was passed to `conductor` and keep Talk available for conversation or Remind decisions.
