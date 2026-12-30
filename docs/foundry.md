# Foundry (Optional)

RoomDeck includes an optional, read-only overview page called **Foundry** that maps live rooms and projects in a single view (`You -> Conductor -> Projects -> Rooms`). It runs inside the existing RoomDeck server with no extra port, daemon, or dependency.

## Defaults

- **OFF by default** for both fresh installs and upgrades.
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

Then open `/foundry` on your existing RoomDeck URL (or click the Foundry icon in the sidebar).

- **Without TaskBoard**: Foundry still works and shows `You -> Conductor -> Rooms` (standalone).
- **With TaskBoard**: When `taskboard.enabled` is also `true`, Foundry opens the SQLite database strictly read-only (`mode=ro`, `PRAGMA query_only = ON`) to group live rooms under their linked projects.

## Security Notes

- **View-only**: Foundry exposes only `GET /foundry` and `GET /api/foundry`; it has no `POST` actions. All replies and room starts happen in the Deck.
- **Same access checks**: `/foundry` and `/api/foundry` run after RoomDeck's existing `_allowed()` Host, Origin, and `site.devices` checks.
- **Strict CSP**: `/foundry` serves with `script-src 'self'`, `style-src 'self'`, and `frame-ancestors 'none'`. Direct access to `/static/foundry.html` always returns `404`.
- **Minimal allowlisted payload**: `/api/foundry` returns only card-level fields (`name`, `ref`, `title`, `state`, `client`, `model`, `effort`, `project`, `task`). Working directories, session IDs, raw summaries, command texts, artifacts, and Yes/No drafts are never sent. Approvals show only `Waiting for approval`.
- **Safe links**: Links back to the Deck carry a 12-hex `ref` hash for one life of a room so a reopened room with the same number is never opened by mistake.
- **Shared 2 s cache**: Requests to `/api/foundry` share a 2-second cached snapshot under a lock, and the page polls every 5 seconds while visible.

## Turn Off / Roll Back

Set `"foundry": {"enabled": false}` in `~/.config/roomdeck/config.json` and restart RoomDeck. Foundry makes no schema changes and stores no persistent data.
