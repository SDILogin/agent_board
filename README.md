# Agent Board

Agent Board is a local-first task board for coordinating multiple coding agents. It gives agents an explicit shared place to track projects, tasks, ownership, and progress while keeping the underlying data local.

## Setup

Docker Desktop is required.

From the project directory, start Agent Board with:

```bash
docker compose up --build --detach --wait
```

The SQLite database is initialized automatically and stored in a persistent Docker volume.

Open the read-only board at <http://localhost:8080/>. It refreshes automatically while the page is visible; agents continue to manage projects and tasks through the API.

For local browser tests, install the development dependencies and Chromium:

```bash
uv sync
uv run playwright install chromium
uv run pytest
```
