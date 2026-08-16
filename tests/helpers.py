from __future__ import annotations

from pathlib import Path
from typing import Any

API = "/api/agent_board"


def project_url(project_id: int) -> str:
    return f"{API}/projects/{project_id}"


def project_tasks_url(project_id: int) -> str:
    return f"{project_url(project_id)}/tasks"


def task_url(task_id: int) -> str:
    return f"{API}/tasks/{task_id}"


def claim_url(task_id: int) -> str:
    return f"{task_url(task_id)}/claim"


def release_url(task_id: int) -> str:
    return f"{task_url(task_id)}/release"


def complete_url(task_id: int) -> str:
    return f"{task_url(task_id)}/complete"


def reopen_url(task_id: int) -> str:
    return f"{task_url(task_id)}/reopen"


def notes_url(task_id: int) -> str:
    return f"{task_url(task_id)}/notes"


def events_url(task_id: int) -> str:
    return f"{task_url(task_id)}/events"


def create_project(client, name: str) -> dict[str, Any]:
    response = client.post(f"{API}/projects", json={"name": name})
    assert response.status_code == 201, response.get_json()
    return response.get_json()


def create_task(
    client,
    project_id: int,
    title: str = "Example task",
    description: str = "Example task description.",
    session_id: str | None = None,
    **extra,
) -> dict[str, Any]:
    body: dict[str, Any] = {"title": title, "description": description}
    if session_id is not None:
        body["session_id"] = session_id
    body.update(extra)
    response = client.post(project_tasks_url(project_id), json=body)
    assert response.status_code == 201, response.get_json()
    return response.get_json()


def claim(client, task_id: int, session_id: str) -> dict[str, Any]:
    response = client.post(claim_url(task_id), json={"session_id": session_id})
    assert response.status_code == 200, response.get_json()
    return response.get_json()


def complete(client, task_id: int, session_id: str) -> dict[str, Any]:
    response = client.post(complete_url(task_id), json={"session_id": session_id})
    assert response.status_code == 200, response.get_json()
    return response.get_json()


def release(client, task_id: int, session_id: str) -> dict[str, Any]:
    response = client.post(release_url(task_id), json={"session_id": session_id})
    assert response.status_code == 200, response.get_json()
    return response.get_json()


def reopen(client, task_id: int, session_id: str | None = None) -> dict[str, Any]:
    body = {} if session_id is None else {"session_id": session_id}
    response = client.post(reopen_url(task_id), json=body)
    assert response.status_code == 200, response.get_json()
    return response.get_json()


def add_note(client, task_id: int, text: str, session_id: str | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {"text": text}
    if session_id is not None:
        body["session_id"] = session_id
    response = client.post(notes_url(task_id), json=body)
    assert response.status_code == 201, response.get_json()
    return response.get_json()


def items(response) -> list[dict[str, Any]]:
    assert response.status_code == 200, response.get_json()
    return response.get_json()["items"]


def assert_json_error(response, status: int):
    assert response.status_code == status, response.get_json()
    payload = response.get_json()
    assert isinstance(payload, dict)
    assert isinstance(payload.get("error"), dict)
    assert isinstance(payload["error"].get("message"), str)


def assert_task_shape(task: dict[str, Any]):
    assert set(task) >= {
        "id", "project_id", "title", "description", "state", "owner_session_id",
        "claimed_at", "created_at", "updated_at",
    }
    assert "position" not in task


def new_client(app_factory, database_path: Path):
    return app_factory(database_path).test_client()
