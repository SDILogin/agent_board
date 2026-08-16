PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
) STRICT;

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    state TEXT NOT NULL DEFAULT 'todo'
        CHECK (state IN ('todo', 'in_progress', 'done')),
    position INTEGER NOT NULL DEFAULT 0,
    owner_session_id TEXT,
    claimed_at TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
    CHECK (
        (state = 'todo' AND owner_session_id IS NULL AND claimed_at IS NULL)
        OR
        (state IN ('in_progress', 'done') AND owner_session_id IS NOT NULL AND claimed_at IS NOT NULL)
    )
) STRICT;

CREATE TABLE IF NOT EXISTS task_events (
    id INTEGER PRIMARY KEY,
    task_id INTEGER NOT NULL,
    session_id TEXT,
    event_type TEXT NOT NULL,
    from_state TEXT CHECK (from_state IS NULL OR from_state IN ('todo', 'in_progress', 'done')),
    to_state TEXT CHECK (to_state IS NULL OR to_state IN ('todo', 'in_progress', 'done')),
    message TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE
) STRICT;

CREATE INDEX IF NOT EXISTS tasks_project_state_position_idx
    ON tasks(project_id, state, position, id);

CREATE INDEX IF NOT EXISTS task_events_task_id_id_idx
    ON task_events(task_id, id);

PRAGMA user_version = 2;

COMMIT;
