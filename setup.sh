#!/bin/sh

set -eu

project_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)

if ! command -v docker >/dev/null 2>&1; then
    echo "Docker is required. Install Docker Desktop and run setup again." >&2
    exit 1
fi

if ! docker info >/dev/null 2>&1; then
    echo "The Docker daemon is not available. Start Docker Desktop and run setup again." >&2
    exit 1
fi

if ! docker compose version >/dev/null 2>&1; then
    echo "Docker Compose is required. Install the Docker Compose plugin and run setup again." >&2
    exit 1
fi

echo "Starting Agent Board..."
docker compose \
    --project-directory "$project_dir" \
    --file "$project_dir/compose.yaml" \
    up --build --detach --wait

installed=0

if command -v codex >/dev/null 2>&1; then
    "$project_dir/integrations/codex/install.sh"
    installed=$((installed + 1))
fi

if command -v claude >/dev/null 2>&1; then
    "$project_dir/integrations/claude-code/install.sh"
    installed=$((installed + 1))
fi

if command -v gemini >/dev/null 2>&1; then
    "$project_dir/integrations/gemini/install.sh"
    installed=$((installed + 1))
fi

if [ "$installed" -eq 0 ]; then
    echo "No supported coding agents detected; no agent skills were installed."
fi

echo "Agent Board is ready at http://localhost:8080/"
