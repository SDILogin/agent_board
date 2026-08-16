import json
from datetime import datetime, timezone

from flask import Blueprint, current_app, jsonify, request

from .db import get_db


api_bp = Blueprint("agent_board_api", __name__, url_prefix="/api/agent_board")


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _payload():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return None
    return payload


def _required_text(payload, key):
    value = payload.get(key) if payload else None
    if not isinstance(value, str) or not value.strip():
        return None
    return value.strip()


def _optional_text(payload, key, default=""):
    value = payload.get(key, default) if payload else default
    if not isinstance(value, str):
        return None
    return value


def _integer(value, default=None):
    if value is None and default is not None:
        return default
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _project(row):
    return dict(row)


def _task(row):
    return dict(row)


def _event(row):
    return dict(row)


def _error(message, status):
    return jsonify(error={"message": message}), status


def _project_or_404(project_id):
    row = get_db().execute(
        "SELECT id, name, created_at FROM projects WHERE id = ?", (project_id,)
    ).fetchone()
    return row


def _task_or_404(task_id):
    return get_db().execute(
        """SELECT id, project_id, title, description, state, position,
                  owner_session_id, claimed_at, created_at, updated_at
           FROM tasks WHERE id = ?""",
        (task_id,),
    ).fetchone()


@api_bp.post("/projects")
def create_project():
    payload = _payload()
    name = _required_text(payload, "name")
    if name is None:
        return _error("name must be a non-empty string", 400)

    db = get_db()
    cursor = db.execute("INSERT INTO projects(name) VALUES (?)", (name,))
    db.commit()
    row = _project_or_404(cursor.lastrowid)
    return jsonify(_project(row)), 201


@api_bp.get("/projects")
def list_projects():
    rows = get_db().execute(
        "SELECT id, name, created_at FROM projects ORDER BY id"
    ).fetchall()
    return jsonify(items=[_project(row) for row in rows])


@api_bp.post("/projects/<int:project_id>/tasks")
def create_task(project_id):
    if _project_or_404(project_id) is None:
        return _error("project not found", 404)

    payload = _payload()
    title = _required_text(payload, "title")
    session_id = _required_text(payload, "session_id")
    description = _optional_text(payload, "description")
    position = _integer(payload.get("position") if payload else None, 0)
    if title is None or session_id is None:
        return _error("title and session_id must be non-empty strings", 400)
    if description is None or position is None:
        return _error("description must be a string and position must be an integer", 400)

    db = get_db()
    now = _now()
    try:
        db.execute("BEGIN IMMEDIATE")
        cursor = db.execute(
            """INSERT INTO tasks(
                   project_id, title, description, position, created_at, updated_at
               ) VALUES (?, ?, ?, ?, ?, ?)""",
            (project_id, title, description, position, now, now),
        )
        task_id = cursor.lastrowid
        db.execute(
            """INSERT INTO task_events(task_id, session_id, event_type, to_state)
               VALUES (?, ?, 'task_created', 'todo')""",
            (task_id, session_id),
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return jsonify(_task(_task_or_404(task_id))), 201


@api_bp.get("/projects/<int:project_id>/tasks")
def list_tasks(project_id):
    if _project_or_404(project_id) is None:
        return _error("project not found", 404)
    rows = get_db().execute(
        """SELECT id, project_id, title, description, state, position,
                  owner_session_id, claimed_at, created_at, updated_at
           FROM tasks WHERE project_id = ? ORDER BY position, id""",
        (project_id,),
    ).fetchall()
    return jsonify(items=[_task(row) for row in rows])


@api_bp.post("/tasks/<int:task_id>/claim")
def claim_task(task_id):
    payload = _payload()
    session_id = _required_text(payload, "session_id")
    if session_id is None:
        return _error("session_id must be a non-empty string", 400)

    db = get_db()
    now = _now()
    try:
        db.execute("BEGIN IMMEDIATE")
        cursor = db.execute(
            """UPDATE tasks
               SET state = 'in_progress', owner_session_id = ?, claimed_at = ?, updated_at = ?
               WHERE id = ? AND state = 'todo'""",
            (session_id, now, now, task_id),
        )
        if cursor.rowcount != 1:
            db.rollback()
            task = _task_or_404(task_id)
            if task is None:
                return _error("task not found", 404)
            return _error("task is not available to claim", 409)
        db.execute(
            """INSERT INTO task_events(task_id, session_id, event_type, from_state, to_state)
               VALUES (?, ?, 'claimed', 'todo', 'in_progress')""",
            (task_id, session_id),
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return jsonify(_task(_task_or_404(task_id)))


@api_bp.post("/tasks/<int:task_id>/complete")
def complete_task(task_id):
    payload = _payload()
    session_id = _required_text(payload, "session_id")
    if session_id is None:
        return _error("session_id must be a non-empty string", 400)

    task = _task_or_404(task_id)
    if task is None:
        return _error("task not found", 404)
    if task["state"] != "in_progress":
        return _error("only in-progress tasks can be completed", 409)
    if task["owner_session_id"] != session_id:
        return _error("task is owned by another session", 403)

    db = get_db()
    now = _now()
    try:
        db.execute("BEGIN IMMEDIATE")
        cursor = db.execute(
            """UPDATE tasks SET state = 'done', updated_at = ?
               WHERE id = ? AND state = 'in_progress' AND owner_session_id = ?""",
            (now, task_id, session_id),
        )
        if cursor.rowcount != 1:
            db.rollback()
            return _error("task ownership changed; retry the operation", 409)
        db.execute(
            """INSERT INTO task_events(task_id, session_id, event_type, from_state, to_state)
               VALUES (?, ?, 'completed', 'in_progress', 'done')""",
            (task_id, session_id),
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return jsonify(_task(_task_or_404(task_id)))


@api_bp.post("/tasks/<int:task_id>/notes")
def add_note(task_id):
    payload = _payload()
    session_id = _required_text(payload, "session_id")
    text = _required_text(payload, "text")
    if session_id is None or text is None:
        return _error("session_id and text must be non-empty strings", 400)
    if _task_or_404(task_id) is None:
        return _error("task not found", 404)

    db = get_db()
    cursor = db.execute(
        """INSERT INTO task_events(task_id, session_id, event_type, message)
           VALUES (?, ?, 'note', ?)""",
        (task_id, session_id, text),
    )
    db.commit()
    row = db.execute(
        """SELECT id, task_id, session_id, event_type, from_state, to_state, message, created_at
           FROM task_events WHERE id = ?""",
        (cursor.lastrowid,),
    ).fetchone()
    return jsonify(_event(row)), 201


@api_bp.get("/tasks/<int:task_id>/events")
def list_events(task_id):
    if _task_or_404(task_id) is None:
        return _error("task not found", 404)
    rows = get_db().execute(
        """SELECT id, task_id, session_id, event_type, from_state, to_state, message, created_at
           FROM task_events WHERE task_id = ? ORDER BY id""",
        (task_id,),
    ).fetchall()
    return jsonify(items=[_event(row) for row in rows])


@api_bp.get("/openapi.json")
def openapi_document():
    with current_app.config["OPENAPI_PATH"].open(encoding="utf-8") as handle:
        return jsonify(json.load(handle))
