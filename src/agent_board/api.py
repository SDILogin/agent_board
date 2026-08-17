"""HTTP API for Agent Board."""

import json
from datetime import datetime, timezone

from flask import Blueprint, current_app, jsonify, request
from werkzeug.exceptions import BadRequest

from .db import get_db

api_bp = Blueprint("agent_board_api", __name__, url_prefix="/api/agent_board")

MAX_NAME = 200
MAX_TITLE = 200
MAX_SESSION = 200
MAX_DESCRIPTION = 10_000
MAX_NOTE = 10_000


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def error_response(code, message, status):
    return jsonify(error={"code": code, "message": message}), status


def _json_body(*, allowed=(), required=True):
    if not request.is_json:
        if required:
            return None, error_response("unsupported_media_type", "Content-Type must be application/json", 415)
        return {}, None
    try:
        payload = request.get_json(silent=False)
    except BadRequest:
        return None, error_response("invalid_json", "Request body must contain valid JSON", 400)
    if not isinstance(payload, dict):
        return None, error_response("invalid_json", "Request body must be a JSON object", 400)
    unknown = set(payload) - set(allowed)
    if unknown:
        return None, error_response("unknown_field", f"Unknown field(s): {', '.join(sorted(unknown))}", 400)
    return payload, None


def _text(payload, key, *, required=False, maximum=MAX_DESCRIPTION, allow_blank=False):
    if key not in payload:
        return (None, f"{key} is required") if required else (None, None)
    value = payload[key]
    if not isinstance(value, str):
        return None, f"{key} must be a string"
    if not allow_blank and not value.strip():
        return None, f"{key} must be a non-empty string"
    if len(value) > maximum:
        return None, f"{key} exceeds the {maximum}-character limit"
    return (value if allow_blank else value.strip()), None


def _session(payload, *, required=False):
    return _text(payload, "session_id", required=required, maximum=MAX_SESSION)


def _no_query():
    return error_response("unsupported_parameter", "Query parameters are not supported", 400) if request.args else None


def _dict(row):
    return dict(row) if row is not None else None


def _project_row(project_id):
    return get_db().execute("SELECT id, name, created_at, updated_at FROM projects WHERE id = ?", (project_id,)).fetchone()


def _task_row(task_id):
    return get_db().execute(
        """SELECT id, project_id, title, description, state, owner_session_id,
                  claimed_at, created_at, updated_at FROM tasks WHERE id = ?""", (task_id,)
    ).fetchone()


def _event_row(event_id):
    return get_db().execute(
        """SELECT id, task_id, session_id, event_type, from_state, to_state,
                  message, created_at FROM task_events WHERE id = ?""", (event_id,)
    ).fetchone()


def _tx(callback):
    db = get_db()
    try:
        db.execute("BEGIN IMMEDIATE")
        result = callback(db)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


@api_bp.get("")
def api_index():
    return jsonify(name="Agent Board API", version="1", links={
        "health": "/health", "projects": "/api/agent_board/projects",
        "openapi": "/api/agent_board/openapi.json",
    })


@api_bp.get("/openapi.json")
def openapi_document():
    with current_app.config["OPENAPI_PATH"].open(encoding="utf-8") as handle:
        return jsonify(json.load(handle))


@api_bp.post("/projects")
def create_project():
    payload, failure = _json_body(allowed=("name",))
    if failure:
        return failure
    name, problem = _text(payload, "name", required=True, maximum=MAX_NAME)
    if problem:
        return error_response("invalid_name", problem, 400)
    now = _now()
    db = get_db()
    cursor = db.execute("INSERT INTO projects(name, created_at, updated_at) VALUES (?, ?, ?)", (name, now, now))
    db.commit()
    return jsonify(_dict(_project_row(cursor.lastrowid))), 201


@api_bp.get("/projects")
def list_projects():
    failure = _no_query()
    if failure:
        return failure
    rows = get_db().execute(
        """SELECT projects.id, projects.name, projects.created_at, projects.updated_at,
                  COUNT(CASE WHEN tasks.state = 'todo' THEN 1 END) AS todo_count,
                  COUNT(CASE WHEN tasks.state = 'in_progress' THEN 1 END) AS active_task_count
             FROM projects
             LEFT JOIN tasks ON tasks.project_id = projects.id
            GROUP BY projects.id
            ORDER BY projects.id"""
    ).fetchall()
    return jsonify(items=[_dict(row) for row in rows])


@api_bp.get("/projects/<int:project_id>")
def get_project(project_id):
    row = _project_row(project_id)
    return error_response("not_found", "Project not found", 404) if row is None else jsonify(_dict(row))


@api_bp.patch("/projects/<int:project_id>")
def update_project(project_id):
    if _project_row(project_id) is None:
        return error_response("not_found", "Project not found", 404)
    payload, failure = _json_body(allowed=("name",))
    if failure:
        return failure
    if not payload:
        return error_response("invalid_request", "At least one mutable field is required", 400)
    name, problem = _text(payload, "name", required=True, maximum=MAX_NAME)
    if problem:
        return error_response("invalid_name", problem, 400)
    db = get_db()
    db.execute("UPDATE projects SET name = ?, updated_at = ? WHERE id = ?", (name, _now(), project_id))
    db.commit()
    return jsonify(_dict(_project_row(project_id)))


@api_bp.delete("/projects/<int:project_id>")
def delete_project(project_id):
    if _project_row(project_id) is None:
        return error_response("not_found", "Project not found", 404)
    payload, failure = _json_body(allowed=("confirm",))
    if failure:
        return failure
    if payload.get("confirm") is not True:
        return error_response("confirmation_required", "confirm must be true", 400)
    active = get_db().execute("SELECT 1 FROM tasks WHERE project_id = ? AND state = 'in_progress' LIMIT 1", (project_id,)).fetchone()
    if active:
        return error_response("active_tasks", "Project contains an in-progress task", 409)
    db = get_db()
    db.execute("DELETE FROM projects WHERE id = ?", (project_id,))
    db.commit()
    return ("", 204)


def _task_values(payload, *, require_title=False):
    title, problem = _text(payload, "title", required=require_title, maximum=MAX_TITLE)
    if problem:
        return None, problem
    description, problem = _text(payload, "description", maximum=MAX_DESCRIPTION, allow_blank=True)
    if problem:
        return None, problem
    session_id, problem = _session(payload)
    if problem:
        return None, problem
    return {"title": title, "description": description, "session_id": session_id}, None


@api_bp.post("/projects/<int:project_id>/tasks")
def create_task(project_id):
    if _project_row(project_id) is None:
        return error_response("not_found", "Project not found", 404)
    payload, failure = _json_body(allowed=("title", "description", "session_id"))
    if failure:
        return failure
    values, problem = _task_values(payload, require_title=True)
    if problem:
        return error_response("invalid_task", problem, 400)
    now = _now()
    db = get_db()
    try:
        db.execute("BEGIN IMMEDIATE")
        cursor = db.execute(
            """INSERT INTO tasks(project_id, title, description, state, owner_session_id,
                                  claimed_at, created_at, updated_at)
               VALUES (?, ?, ?, 'todo', NULL, NULL, ?, ?)""",
            (project_id, values["title"], values["description"] or "", now, now),
        )
        task_id = cursor.lastrowid
        db.execute("INSERT INTO task_events(task_id, session_id, event_type, to_state, created_at) VALUES (?, ?, 'creation', 'todo', ?)", (task_id, values["session_id"], now))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return jsonify(_dict(_task_row(task_id))), 201


@api_bp.get("/projects/<int:project_id>/tasks")
def list_tasks(project_id):
    if _project_row(project_id) is None:
        return error_response("not_found", "Project not found", 404)
    failure = _no_query()
    if failure:
        return failure
    rows = get_db().execute(
        """SELECT id, project_id, title, description, state, owner_session_id,
                  claimed_at, created_at, updated_at FROM tasks
           WHERE project_id = ? ORDER BY id""", (project_id,)
    ).fetchall()
    return jsonify(items=[_dict(row) for row in rows])


@api_bp.get("/tasks/<int:task_id>")
def get_task(task_id):
    row = _task_row(task_id)
    return error_response("not_found", "Task not found", 404) if row is None else jsonify(_dict(row))


@api_bp.patch("/tasks/<int:task_id>")
def update_task(task_id):
    task = _task_row(task_id)
    if task is None:
        return error_response("not_found", "Task not found", 404)
    payload, failure = _json_body(allowed=("title", "description", "session_id"))
    if failure:
        return failure
    if not payload or not ({"title", "description"} & set(payload)):
        return error_response("invalid_request", "title or description is required", 400)
    values, problem = _task_values(payload)
    if problem:
        return error_response("invalid_task", problem, 400)
    if task["state"] == "done":
        return error_response("invalid_state", "Completed tasks must be reopened before editing", 409)
    if task["state"] == "in_progress" and values["session_id"] != task["owner_session_id"]:
        return error_response("not_owner", "Task is owned by another session", 403)
    title = values["title"] if "title" in payload else task["title"]
    description = values["description"] if "description" in payload else task["description"]
    now = _now()

    def mutate(db):
        db.execute("UPDATE tasks SET title = ?, description = ?, updated_at = ? WHERE id = ?", (title, description or "", now, task_id))
        db.execute("INSERT INTO task_events(task_id, session_id, event_type, message, created_at) VALUES (?, ?, 'update', ?, ?)", (task_id, values["session_id"], "Task metadata updated", now))
    _tx(mutate)
    return jsonify(_dict(_task_row(task_id)))


@api_bp.delete("/tasks/<int:task_id>")
def delete_task(task_id):
    task = _task_row(task_id)
    if task is None:
        return error_response("not_found", "Task not found", 404)
    payload, failure = _json_body(allowed=("confirm",))
    if failure:
        return failure
    if payload.get("confirm") is not True:
        return error_response("confirmation_required", "confirm must be true", 400)
    if task["state"] == "in_progress":
        return error_response("active_task", "In-progress tasks cannot be deleted", 409)
    db = get_db()
    db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    db.commit()
    return ("", 204)


def _owned_transition(task_id, session_id, *, action, target, event_type):
    task = _task_row(task_id)
    if task is None:
        return error_response("not_found", "Task not found", 404)
    if task["state"] != "in_progress":
        return error_response("invalid_state", f"Only in-progress tasks can be {action}", 409)
    if task["owner_session_id"] != session_id:
        return error_response("not_owner", "Task is owned by another session", 403)
    now = _now()

    def mutate(db):
        if target == "done":
            db.execute("UPDATE tasks SET state = 'done', updated_at = ? WHERE id = ? AND state = 'in_progress' AND owner_session_id = ?", (now, task_id, session_id))
        else:
            db.execute("UPDATE tasks SET state = 'todo', owner_session_id = NULL, claimed_at = NULL, updated_at = ? WHERE id = ? AND state = 'in_progress' AND owner_session_id = ?", (now, task_id, session_id))
        db.execute("INSERT INTO task_events(task_id, session_id, event_type, from_state, to_state, created_at) VALUES (?, ?, ?, 'in_progress', ?, ?)", (task_id, session_id, event_type, target, now))
    _tx(mutate)
    return jsonify(_dict(_task_row(task_id)))


@api_bp.post("/tasks/<int:task_id>/claim")
def claim_task(task_id):
    payload, failure = _json_body(allowed=("session_id",))
    if failure:
        return failure
    session_id, problem = _session(payload, required=True)
    if problem:
        return error_response("invalid_session", problem, 400)
    now = _now()
    db = get_db()
    try:
        db.execute("BEGIN IMMEDIATE")
        task = _task_row(task_id)
        if task is None:
            db.rollback()
            return error_response("not_found", "Task not found", 404)
        if task["state"] != "todo":
            db.rollback()
            return error_response("conflict", "Task is not available to claim", 409)
        db.execute("UPDATE tasks SET state = 'in_progress', owner_session_id = ?, claimed_at = ?, updated_at = ? WHERE id = ? AND state = 'todo'", (session_id, now, now, task_id))
        db.execute("INSERT INTO task_events(task_id, session_id, event_type, from_state, to_state, created_at) VALUES (?, ?, 'claim', 'todo', 'in_progress', ?)", (task_id, session_id, now))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return jsonify(_dict(_task_row(task_id)))


def _action_payload():
    payload, failure = _json_body(allowed=("session_id",))
    if failure:
        return None, failure
    session_id, problem = _session(payload, required=True)
    if problem:
        return None, error_response("invalid_session", problem, 400)
    return session_id, None


@api_bp.post("/tasks/<int:task_id>/release")
def release_task(task_id):
    session_id, failure = _action_payload()
    if failure:
        return failure
    return _owned_transition(task_id, session_id, action="released", target="todo", event_type="release")


@api_bp.post("/tasks/<int:task_id>/complete")
def complete_task(task_id):
    session_id, failure = _action_payload()
    if failure:
        return failure
    return _owned_transition(task_id, session_id, action="completed", target="done", event_type="completion")


@api_bp.post("/tasks/<int:task_id>/reopen")
def reopen_task(task_id):
    payload, failure = _json_body(allowed=("session_id",))
    if failure:
        return failure
    session_id, problem = _session(payload)
    if problem:
        return error_response("invalid_session", problem, 400)
    task = _task_row(task_id)
    if task is None:
        return error_response("not_found", "Task not found", 404)
    if task["state"] != "done":
        return error_response("invalid_state", "Only completed tasks can be reopened", 409)
    now = _now()

    def mutate(db):
        db.execute("UPDATE tasks SET state = 'todo', owner_session_id = NULL, claimed_at = NULL, updated_at = ? WHERE id = ? AND state = 'done'", (now, task_id))
        db.execute("INSERT INTO task_events(task_id, session_id, event_type, from_state, to_state, created_at) VALUES (?, ?, 'reopen', 'done', 'todo', ?)", (task_id, session_id, now))
    _tx(mutate)
    return jsonify(_dict(_task_row(task_id)))


@api_bp.post("/tasks/<int:task_id>/notes")
def add_note(task_id):
    payload, failure = _json_body(allowed=("session_id", "text"))
    if failure:
        return failure
    if _task_row(task_id) is None:
        return error_response("not_found", "Task not found", 404)
    text, problem = _text(payload, "text", required=True, maximum=MAX_NOTE)
    if problem:
        return error_response("invalid_note", problem, 400)
    session_id, problem = _session(payload)
    if problem:
        return error_response("invalid_session", problem, 400)
    now = _now()

    def mutate(db):
        cursor = db.execute("INSERT INTO task_events(task_id, session_id, event_type, message, created_at) VALUES (?, ?, 'note', ?, ?)", (task_id, session_id, text, now))
        return cursor.lastrowid
    event_id = _tx(mutate)
    return jsonify(_dict(_event_row(event_id))), 201


@api_bp.get("/tasks/<int:task_id>/events")
def list_events(task_id):
    if _task_row(task_id) is None:
        return error_response("not_found", "Task not found", 404)
    failure = _no_query()
    if failure:
        return failure
    rows = get_db().execute("SELECT id, task_id, session_id, event_type, from_state, to_state, message, created_at FROM task_events WHERE task_id = ? ORDER BY id", (task_id,)).fetchall()
    return jsonify(items=[_dict(row) for row in rows])
