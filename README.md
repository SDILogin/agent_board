# Agent Board

Local-first task board for coordinating coding agents. Projects and tasks are stored locally.

## Run

Requires Docker Desktop.

From the project directory:

```bash
./setup.sh
```

The script starts Agent Board and installs the shared `agent-board` skill for detected Codex, Claude Code, or Gemini CLI installations.

![Agent Board screenshot](docs/images/agent-board.png)

Open the board at <http://localhost:8080/>.

## Test

```bash
uv sync
uv run playwright install chromium
uv run pytest
```
