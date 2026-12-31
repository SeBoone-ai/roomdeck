# Foundry (Optional)

RoomDeck includes an optional overview page called **Foundry** that shows live work across projects in two synchronized views: **Live** workflow bands (`Projects | Waiting | Plan | Build | Review | Done`) and a 5-column **Kanban** board (`Open | Doing | Waiting | Needs you | Done`). It runs inside the existing RoomDeck server with no extra port, daemon, or dependency.

## Defaults

- **Fresh launcher installs (`sh launch.sh` / `.\launch.ps1`)**: Enabled automatically (`"foundry": {"enabled": true}` is written into `~/.config/roomdeck/config.json` as part of `stack.mode: "full"`).
- **Upgrades from v0.5.0 & manual direct server runs**: OFF when the key is missing (`sh launch.sh --full` enables it while keeping any explicit `false` value).
- While OFF, the Foundry sidebar link is hidden, `/foundry` and `/api/foundry` return `404`, and no file or database is created.

## Enable Foundry

Add this block to `~/.config/roomdeck/config.json` and restart RoomDeck:

```json
{
  "foundry": {
    "enabled": true
  }
}
```

Then open `/foundry` (or `/foundry?mode=kanban`) on your existing RoomDeck URL, or click the Foundry icon in the sidebar.

- **Without TaskBoard**: Foundry still works and shows live room cards in their workflow lanes; Kanban is hidden.
- **With TaskBoard**: When `taskboard.enabled` is also `true`, Foundry opens the SQLite database strictly read-only (`mode=ro`, `PRAGMA query_only = ON`) to compute the shared `flow` payload from TaskBoard rows, linked rooms, and open Remind asks.

## Lanes and `--lane`

The **Live** view places each card in one column from a shared server-side rule (`roomdeck/foundry_flow.py`):

- **`Waiting`**: waiting on something, paused, resting, or queued without an explicit lane.
- **`Plan`**, **`Build`**, **`Review`**: assigned from the job's lane. Without an explicit lane, active work defaults to `Build` and review-only rooms (`rev-*` or `consult-*`) show in `Review`.
- **`Done`**: recently finished tasks (`done_counts` are calculated before display caps).

Inside each project band, connected `after` dependency chains stay contiguous, and clusters (as well as project bands) sort dynamically by live urgency (`Needs you` → active work → ready/open → waiting by due date → done).

To place a routed job explicitly in a lane, pass `--lane` to `roomdeck-topics route`:

```sh
roomdeck-topics route <task-key> "<out>" <room-N> --label "<label>" --lane plan|build|review
```

The lane is stored on the job and carried forward when the job is re-routed. RoomDeck never guesses lanes from task titles.

## Side View

Clicking any card opens the right side view without leaving `/foundry`:

- **Details**: state, project, due date, linked rooms, client/model, and links to Deck and TaskBoard.
- **Room**: embeds the live room via same-origin `./?embed=room&room=<name>&ref=<ref>`. When a room has several linked rooms, chips switch between them (working rooms first). Closing the side view removes the iframe while the room keeps running.
- **Remind**: clicking the header bell or a **Needs you** card embeds `./?embed=remind` with the matching ask or action highlighted.

## Security Notes

- **View-only endpoints**: Foundry itself exposes only `GET /foundry` and `GET /api/foundry`; it has no `POST` actions. Replies and room starts happen through the existing Deck endpoints inside the same-origin `ref`-guarded side-view embed.
- **Same access checks**: `/foundry` and `/api/foundry` run after RoomDeck's existing `_allowed()` Host, Origin, and `site.devices` checks.
- **Strict CSP**: `/foundry` serves with `script-src 'self'`, `style-src 'self'`, `frame-src 'self'`, and `frame-ancestors 'none'`. Direct access to `/static/foundry.html` always returns `404`.
- **Frame headers**: Only `GET /?embed=room` and `GET /?embed=remind` allow same-origin framing (`frame-ancestors 'self'`, `X-Frame-Options: SAMEORIGIN`). All other responses stay `DENY` / `'none'`.
- **Minimal allowlisted payload**: `/api/foundry` returns only card-level fields (`name`, `ref`, `title`, `state`, `client`, `model`, `effort`, `project`, `task`, `action` 12-hex hash, `flow` nodes/done/cols). Working directories, session IDs, raw summaries, command texts, artifacts, and Yes/No drafts are never sent. Approvals show their full command only inside the room embed with `verify_dialog_command` and the 500ms guard.
- **Room-life `ref` guard**: Links and embeds carry a 12-hex `ref` hash for one life of a room. Streams and writes verify `ref` so a reopened room with the same name never receives input or leaks lines across lives.
- **Shared 2 s cache**: Requests to `/api/foundry` share a 2-second cached snapshot under a lock, and the page polls every 5 seconds while visible.

## Turn Off / Roll Back

Set `"foundry": {"enabled": false}` in `~/.config/roomdeck/config.json` and restart RoomDeck. Foundry makes no schema changes and stores no persistent data.
