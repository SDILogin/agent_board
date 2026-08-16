import json
import re

import pytest
from openapi_spec_validator import validate

from agent_board import create_app


@pytest.fixture()
def app(tmp_path):
    return create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "agent_board_test.db"),
        }
    )


@pytest.fixture()
def client(app):
    return app.test_client()


def _create_project(client, name):
    response = client.post("/api/agent_board/projects", json={"name": name})
    assert response.status_code == 201
    return response.get_json()


def _create_task(client, project_id, title, description, position, session_id):
    response = client.post(
        f"/api/agent_board/projects/{project_id}/tasks",
        json={
            "title": title,
            "description": description,
            "position": position,
            "session_id": session_id,
        },
    )
    assert response.status_code == 201
    return response.get_json()


def _claim(client, task_id, session_id):
    response = client.post(
        f"/api/agent_board/tasks/{task_id}/claim", json={"session_id": session_id}
    )
    assert response.status_code == 200
    return response.get_json()


def _complete(client, task_id, session_id):
    response = client.post(
        f"/api/agent_board/tasks/{task_id}/complete", json={"session_id": session_id}
    )
    assert response.status_code == 200
    return response.get_json()


def _note(client, task_id, session_id, text):
    response = client.post(
        f"/api/agent_board/tasks/{task_id}/notes",
        json={"session_id": session_id, "text": text},
    )
    assert response.status_code == 201
    return response.get_json()


def test_agent_workflow_uses_two_projects_and_task_lifecycle(client, app, tmp_path):
    frontend = _create_project(client, "Frontend")
    backend = _create_project(client, "Backend")

    frontend_board = _create_task(
        client,
        frontend["id"],
        "Render the three-column Kanban board",
        "Display TODO, IN PROGRESS, and DONE columns and place every task in the column matching its state.",
        10,
        "frontend-planner",
    )
    frontend_controls = _create_task(
        client,
        frontend["id"],
        "Add task creation and movement controls",
        "Allow users to create tasks and perform valid lifecycle actions while clearly displaying API errors.",
        20,
        "frontend-planner",
    )
    frontend_responsive = _create_task(
        client,
        frontend["id"],
        "Preserve board usability on narrow screens",
        "Keep the board readable and operable on phone-sized browser windows without hiding task details.",
        30,
        "frontend-planner",
    )
    backend_claim = _create_task(
        client,
        backend["id"],
        "Implement atomic task claiming",
        "Claim a todo task in one SQLite transaction and return a conflict when another session already owns it.",
        10,
        "backend-planner",
    )
    backend_events = _create_task(
        client,
        backend["id"],
        "Record task lifecycle events",
        "Append creation, claim, completion, and note events with session identifiers and timestamps.",
        20,
        "backend-planner",
    )
    backend_openapi = _create_task(
        client,
        backend["id"],
        "Publish the OpenAPI contract",
        "Expose and validate the API description for project, task, lifecycle, note, and event endpoints.",
        30,
        "backend-planner",
    )

    _note(client, frontend_board["id"], "frontend-agent", "Keep the columns readable on compact screens.")
    _note(client, backend_events["id"], "backend-agent", "Include the session ID on every lifecycle event.")

    _claim(client, frontend_board["id"], "frontend-agent")
    done_frontend = _complete(client, frontend_board["id"], "frontend-agent")
    _claim(client, frontend_controls["id"], "frontend-agent")
    _claim(client, backend_claim["id"], "backend-agent")
    _claim(client, backend_events["id"], "backend-agent")
    _complete(client, backend_events["id"], "backend-agent")

    assert done_frontend["state"] == "done"
    assert frontend_responsive["state"] == "todo"
    assert backend_openapi["state"] == "todo"

    forbidden = client.post(
        f"/api/agent_board/tasks/{frontend_controls['id']}/complete",
        json={"session_id": "other-agent"},
    )
    assert forbidden.status_code == 403
    conflict = client.post(
        f"/api/agent_board/tasks/{frontend_controls['id']}/claim",
        json={"session_id": "other-agent"},
    )
    assert conflict.status_code == 409

    frontend_tasks = client.get(
        f"/api/agent_board/projects/{frontend['id']}/tasks"
    ).get_json()["items"]
    backend_tasks = client.get(
        f"/api/agent_board/projects/{backend['id']}/tasks"
    ).get_json()["items"]
    assert [task["title"] for task in frontend_tasks] == [
        "Render the three-column Kanban board",
        "Add task creation and movement controls",
        "Preserve board usability on narrow screens",
    ]
    assert [task["state"] for task in frontend_tasks] == ["done", "in_progress", "todo"]
    assert [task["state"] for task in backend_tasks] == ["in_progress", "done", "todo"]

    events = client.get(
        f"/api/agent_board/tasks/{frontend_board['id']}/events"
    ).get_json()["items"]
    assert [event["event_type"] for event in events] == [
        "task_created",
        "note",
        "claimed",
        "completed",
    ]
    assert events[1]["message"] == "Keep the columns readable on compact screens."

    reopened = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "agent_board_test.db"),
        }
    ).test_client()
    persisted = reopened.get(
        f"/api/agent_board/projects/{frontend['id']}/tasks"
    ).get_json()["items"]
    assert [task["state"] for task in persisted] == ["done", "in_progress", "todo"]


def test_openapi_is_valid_and_covers_public_routes(client, app):
    response = client.get("/api/agent_board/openapi.json")
    assert response.status_code == 200
    document = response.get_json()
    validate(document)

    documented = {
        (path, method.upper())
        for path, item in document["paths"].items()
        for method in item
        if method in {"get", "post", "put", "patch", "delete"}
    }
    registered = set()
    for rule in app.url_map.iter_rules():
        if not (rule.rule == "/health" or rule.rule.startswith("/api/agent_board")):
            continue
        normalized = re.sub(r"<[^:>]+:([^>]+)>", r"{\1}", rule.rule)
        normalized = re.sub(r"<([^>]+)>", r"{\1}", normalized)
        for method in rule.methods - {"HEAD", "OPTIONS"}:
            registered.add((normalized, method))
    assert documented == registered
