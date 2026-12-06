#!/bin/sh
set -eu
cd "$(dirname "$0")"
interpreter=${ROOMDECK_PYTHON:-python3}
if ! command -v "$interpreter" >/dev/null 2>&1 || ! "$interpreter" -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
    echo 'RoomDeck requires Python 3.10 or newer. See the source folder for prerequisite commands in AGENTS.md or set ROOMDECK_PYTHON to an installed interpreter.' >&2
    exit 1
fi
exec "$interpreter" -I install.py "$@"
