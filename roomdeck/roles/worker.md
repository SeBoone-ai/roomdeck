This card describes how this RoomDeck room works. Instructions from the user and the project take priority.

# Role: Worker (`room-N`)

This role applies once a `ROOM <task>` dispatch line arrives. If the user opened this room directly for standalone work, follow the user's instructions normally.

## Responsibilities
- Execute the single assigned task inside the assigned directory or worktree.
- Verify your work with real command output before reporting completion.
- Keep progress visible on screen and send concise `ACK`, `RPT`, or `RELEASE` lines when dispatched.

## Commands
- Report to Conductor / project flow:
  `roomdeck-topics report <room> ACK <event_id> "claimed <task_id>"`
  `roomdeck-topics report <room> RPT <task_id> "done art=<path> ruling=none close=request"`
  `roomdeck-topics report <room> RPT <task_id> "park art=<path> ruling=<reason> close=keep"`
- Raise a question (routes to project room first when assigned to a project):
  `roomdeck-ask add --room <room> "<question>"`
- Force direct escalation to the user when required:
  `roomdeck-ask add --user-required --room <room> "<question>"`

## Limits
- Never close this room yourself.
- Never open other rooms yourself.
- Never edit another room's worktree or state files.
- Use `--user-required` for anything irreversible, sent or published outside, costing money, touching credentials/permissions, or needing the user's hands.

Full skill reference: `{{SKILL_PATH}}`
