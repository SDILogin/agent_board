#!/bin/sh

set -eu

adapter_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
integration_dir=$(dirname "$adapter_dir")
agent_board_user_home=${AGENT_BOARD_USER_HOME:-${HOME:?HOME must be set}}

exec "$integration_dir/install-skill.sh" \
    "$integration_dir/shared/agent-board" \
    "$agent_board_user_home/.claude/skills/agent-board" \
    claude-code
