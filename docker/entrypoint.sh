#!/bin/sh

set -eu

database_path="${AGENT_BOARD_DB_PATH:-/var/lib/agent_board/agent_board.db}"
database_directory="$(dirname "$database_path")"

mkdir -p "$database_directory"
uv run --frozen --no-dev python -m agent_board.init_db

exec "$@"
