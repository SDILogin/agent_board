# Agent Board

Local-first task board for coordinating coding agents. Projects and tasks are stored locally.

## Setup

Requires Docker Desktop.

From the project directory:

```bash
./setup.sh
```

The script installs the shared `agent-board` skill for detected Codex, Claude Code, or Gemini CLI installations.

## Run

```bash
docker compose up --build --detach --wait
```

Open the board at <http://localhost:8080/>.

![Agent Board screenshot](docs/images/agent-board.png)
