# Bundled TaskBoard

RoomDeck includes a lightweight, local-only TaskBoard built on Python 3 stdlib, SQLite, and vanilla JavaScript. No extra server, port, or external runtime dependency is required.

## Defaults

- **Fresh launcher installs (`sh launch.sh` / `.\launch.ps1`)**: Enabled automatically (`"taskboard": {"enabled": true}` is written into `~/.config/roomdeck/config.json` as part of `stack.mode: "full"`).
- **Upgrades from v0.5.0 & manual direct server runs**: OFF when the key is missing (`sh launch.sh --full` enables it while keeping any explicit `false` value).
- While OFF, the TaskBoard link is hidden, `/board` and `/api/board/*` return `404`, and no SQLite database is created.

## Enable TaskBoard

Add this block to `~/.config/roomdeck/config.json` and restart RoomDeck:

```json
{
  "taskboard": {
    "enabled": true
  }
}
```

Then open `/board` on your existing RoomDeck URL (or click the TaskBoard icon in the sidebar).

- Direct links supported on first load:
  - `/board?task=<task_id>` selects that task once if present.
  - `/board?project=<project_id>` sets the project filter once if present.
  - `/board?view=metrics` opens the **Metrics** tab; `/board?view=artifacts` opens the **Artifacts** tab.

## Views: Schedule, Metrics, Artifacts

The TaskBoard header switches between three views (keeping the same project filter):

1. **Schedule** (default): unified **Schedule Timeline** and right side view.
2. **Metrics** (`GET /api/board/metrics`): read-only local metrics computed from the TaskBoard SQLite database — open, **Needs you**, working, overdue, 7-day / 14-day done counts, 14-day daily completions bar chart (marking estimated finish dates), state breakdown chips, and a per-project summary table. Unconnected sources (token usage archive, external quota snapshots, review logs) are listed explicitly as unavailable rather than invented.
3. **Artifacts** (`GET /api/board/artifacts?days=14|30`): read-only list of safe `http://` and `https://` URLs attached to tasks (links, task body, and notes) with kind filter chips (`PR / Issue`, `Docs`, `Video`, `Images`, `Links`) and a quick jump back to the owning task. Non-HTTP schemes and local file browsing are disabled in the public standalone edition.

## Schedule Timeline & Side View

In `v0.7.0`, the TaskBoard list is replaced by a unified **Schedule Timeline**:

- Sticky left task tree (resizable) and time axis share one row element so rows never drift.
- **Day** / **Week** toggle, zoom (`50%`–`200%`), **Today** button, and pinned **Needs you** rows on top.
- **Filled bars** show elapsed work (`Created` → now, or `Created` → finished for done rows). **Dashed extensions** show expected span to a future due date. Diamonds mark due dates (`Overdue` when past and open).
- **Dependency arrows** follow job `after` links without pointing left.
- Clicking a row opens the right side view with **Details** and **Room** (`embed=room`) tabs. On narrow/phone viewports (`390px`), the tree narrows and the side view overlays full width.
- Theme picker shares the same 20 themes and `theme` storage key as Deck and Foundry.

## Data Storage, Dates & Rollback

- Database path: `<ROOMDECK_STATE>/taskboard/board.sqlite3` (default `~/.local/state/roomdeck/taskboard/board.sqlite3`).
- Directory permissions are `0700`; database and backup files are `0600`.
- Uses SQLite WAL mode with `busy_timeout` and optimistic row versioning (`version` column) for concurrent updates across rooms.
- **`task_dates` side table (rollback-safe)**: `v0.7.0` adds an optional `task_dates(task_id, due_date, done_at)` table while keeping `PRAGMA user_version = 1`. Existing populated databases run a one-time automatic backup (`backup_db()`) before creating the table. Because `user_version` stays `1`, `v0.6.0` can still open, read, and write the database on rollback.
- **Finish time estimates**: `done_at` is written only when status genuinely changes to `done` (and cleared on reopen). Rows finished before `v0.7.0`, or modified under `v0.6.0` after a rollback, display their finish date as an estimate ("about").
- Manual backup: `bin/roomdeck-board backup`.

## CLI for AI Rooms

```text
bin/roomdeck-board projects
bin/roomdeck-board add-project "My Project" --dir /path/to/repo
bin/roomdeck-board add "Fix login redirect" --project proj_xxx --done-criteria "Test passes" --due 2027-01-15
bin/roomdeck-board list --open-only
bin/roomdeck-board show task_xxx
bin/roomdeck-board update task_xxx --status waiting --waiting-on "API review" --due 2027-01-20
bin/roomdeck-board link task_xxx room-1
bin/roomdeck-board note task_xxx "Verified locally"
bin/roomdeck-board backup
```

## Row States

States are computed live from task fields, linked rooms, and open Remind asks:

`needs_you` > `working` > `waiting` > `paused` > `unknown` > `idle` > `resting`, plus `done`.

- Unanswered Remind asks or rooms awaiting approval show as `needs_you`.
- Answered asks do not count as `needs_you`.
- Tasks with non-empty remaining items cannot be marked `done`.
- Unreadable room state shows as `unknown`.

## Security Notes

- All task text is rendered as plain text (`textContent`), never injected as HTML.
- Links accept only `http://` and `https://`.
- `/board` is served with a strict `Content-Security-Policy` allowing only same-origin assets (`script-src 'self'`, `style-src 'self'`, `frame-src 'self'`, `frame-ancestors 'none'`).
- All state-changing API endpoints require `POST` and pass RoomDeck's existing Host/Origin/device checks.
