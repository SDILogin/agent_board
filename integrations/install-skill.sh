#!/bin/sh

set -eu

if [ "$#" -ne 3 ]; then
    echo "Usage: install-skill.sh SOURCE_SKILL TARGET_SKILL ADAPTER" >&2
    exit 2
fi

source_skill=$1
target_skill=$2
adapter=$3
marker="$target_skill/.agent-board-managed"

if [ ! -f "$source_skill/SKILL.md" ]; then
    echo "Agent Board skill source is missing: $source_skill/SKILL.md" >&2
    exit 1
fi

case "$adapter" in
    codex|claude-code|gemini) ;;
    *)
        echo "Unsupported Agent Board adapter: $adapter" >&2
        exit 2
        ;;
esac

if [ "$adapter" = "codex" ] && [ ! -f "$source_skill/agents/openai.yaml" ]; then
    echo "Codex adapter metadata is missing: $source_skill/agents/openai.yaml" >&2
    exit 1
fi

if [ -L "$target_skill" ]; then
    echo "Refusing to install through a symbolic link: $target_skill" >&2
    exit 1
fi

if [ -e "$target_skill" ] && [ ! -f "$marker" ]; then
    echo "Refusing to overwrite unmanaged skill: $target_skill" >&2
    exit 1
fi

mkdir -p "$target_skill"
cp "$source_skill/SKILL.md" "$target_skill/SKILL.md"

if [ "$adapter" = "codex" ]; then
    mkdir -p "$target_skill/agents"
    cp "$source_skill/agents/openai.yaml" "$target_skill/agents/openai.yaml"
fi

printf '%s\n' "Managed by Agent Board setup.sh for $adapter." > "$marker"
echo "Installed Agent Board skill for $adapter: $target_skill"
