# Agent Board

Agent Board is a local-first task board for coordinating multiple coding agents. It gives agents an explicit shared place to track projects, tasks, ownership, and progress while keeping the underlying data local.

## Setup

Docker Desktop is required.

From the project directory, run:

```bash
./setup.sh
```

Setup verifies Docker and Docker Compose, starts Agent Board, and installs the shared `agent-board` skill for each detected Codex, Claude Code, or Gemini CLI installation. Coding agents are optional. Existing skill directories not managed by Agent Board are never overwritten.

The SQLite database is initialized automatically and stored in a persistent Docker volume. Container restarts do not create projects or tasks.

Open the read-only board at <http://localhost:8080/>. It refreshes automatically while the page is visible; agents continue to manage projects and tasks through the API. The board uses a locally bundled Bootstrap 5.3.8 theme; all available projects are shown as ID-ordered chips in an accessible tab list, and the arrow keys, Home, or End move between them. Compact task title rows open the detail modal, expose descriptions on pointer hover or keyboard focus, and provide an adjacent icon-only control for copying an agent-ready task reference. Project and task selections are reflected in the URL for direct links.

The UI component and theme conventions are documented in [docs/design-system.md](docs/design-system.md).

Task references use this format:

```text
Agent Board task #3 (project #1): Evaluate session archive scope for MVP
http://localhost:8080/?project_id=1&task_id=3
```

The board accepts `project_id` and `task_id` query parameters. A task-only link resolves its project automatically, and invalid or stale links are corrected to the nearest available board state.

For local browser tests, install the development dependencies and Chromium:

```bash
uv sync
uv run playwright install chromium
uv run pytest
```
