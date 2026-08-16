from .helpers import (
    API,
    assert_json_error,
    assert_task_shape,
    claim,
    complete,
    create_project,
    create_task,
    events_url,
    items,
    project_tasks_url,
    release,
    task_url,
)


def test_realistic_frontend_and_backend_board_workflow(client):
    frontend = create_project(client, "Frontend")
    backend = create_project(client, "Backend")
    frontend_tasks = [
        create_task(
            client,
            frontend["id"],
            "Render the three-column Kanban board",
            "Display TODO, IN PROGRESS, and DONE columns and place each task in its state column.",
        ),
        create_task(
            client,
            frontend["id"],
            "Add task creation and movement controls",
            "Allow users to create tasks and trigger valid lifecycle actions while showing API errors.",
        ),
        create_task(
            client,
            frontend["id"],
            "Preserve board usability on narrow screens",
            "Keep the board readable and operable on phone-sized browser windows.",
        ),
    ]
    backend_tasks = [
        create_task(
            client,
            backend["id"],
            "Implement atomic task claiming",
            "Claim a todo task in one SQLite transaction and reject a competing claim.",
        ),
        create_task(
            client,
            backend["id"],
            "Record task lifecycle events",
            "Append creation, claim, completion, and note events with sessions and timestamps.",
        ),
        create_task(
            client,
            backend["id"],
            "Publish the OpenAPI contract",
            "Expose and validate the API description for projects, tasks, lifecycle, notes, and events.",
        ),
    ]
    client.post(f"{API}/tasks/{frontend_tasks[0]['id']}/notes", json={"text": "Keep the columns obvious."})
    client.post(f"{API}/tasks/{backend_tasks[1]['id']}/notes", json={"text": "Include timestamps."})
    claim(client, frontend_tasks[0]["id"], "frontend-agent")
    complete(client, frontend_tasks[0]["id"], "frontend-agent")
    claim(client, frontend_tasks[1]["id"], "frontend-agent")
    claim(client, backend_tasks[0]["id"], "backend-agent")
    claim(client, backend_tasks[1]["id"], "backend-agent")
    complete(client, backend_tasks[1]["id"], "backend-agent")
    frontend_list = items(client.get(project_tasks_url(frontend["id"])))
    backend_list = items(client.get(project_tasks_url(backend["id"])))
    assert [task["state"] for task in frontend_list] == ["done", "in_progress", "todo"]
    assert [task["state"] for task in backend_list] == ["in_progress", "done", "todo"]
    assert items(client.get(events_url(frontend_tasks[0]["id"]))) [-1]["event_type"] == "completion"


def test_task_creation_without_session_returns_unowned_todo_task(client):
    project = create_project(client, "Frontend")
    task = create_task(client, project["id"])
    assert_task_shape(task)
    assert task["id"] > 0
    assert task["state"] == "todo"
    assert task["owner_session_id"] is None
    assert task["claimed_at"] is None


def test_optional_creation_session_only_attributes_event_not_ownership(client):
    project = create_project(client, "Backend")
    task = create_task(client, project["id"], session_id="creator")
    assert task["owner_session_id"] is None
    assert task["claimed_at"] is None
    events = items(client.get(events_url(task["id"])))
    assert events[0]["event_type"] == "creation"
    assert events[0]["session_id"] == "creator"


def test_task_creation_returns_complete_entity_and_rejects_position(client):
    project = create_project(client, "Project")
    task = create_task(client, project["id"], title="A", description="Details")
    assert task["project_id"] == project["id"]
    assert task["title"] == "A"
    assert task["description"] == "Details"
    assert "position" not in task
    assert_json_error(
        client.post(project_tasks_url(project["id"]), json={"title": "B", "position": 1}),
        400,
    )


def test_tasks_are_listed_in_generated_id_order(client):
    project = create_project(client, "Project")
    first = create_task(client, project["id"], title="First")
    second = create_task(client, project["id"], title="Second")
    listed = items(client.get(project_tasks_url(project["id"])))
    assert [task["id"] for task in listed] == [first["id"], second["id"]]


def test_task_create_validation(client):
    project = create_project(client, "Project")
    url = project_tasks_url(project["id"])
    assert_json_error(client.post(url, json={}), 400)
    assert_json_error(client.post(url, json={"title": "  "}), 400)
    assert_json_error(client.post(url, json={"title": "x" * 201}), 400)
    assert_json_error(client.post(url, json={"title": "x", "description": 7}), 400)
    assert_json_error(client.post(url, json={"title": "x", "description": "x" * 10001}), 400)
    assert_json_error(client.post(url, json={"title": "x", "session_id": "  "}), 400)
    assert_json_error(client.post(url, json={"title": "x", "session_id": "creator", "extra": 1}), 400)
    assert_json_error(client.post(project_tasks_url(99999), json={"title": "x"}), 404)


def test_get_task_and_missing_task(client):
    project = create_project(client, "Project")
    task = create_task(client, project["id"])
    response = client.get(task_url(task["id"]))
    assert response.status_code == 200
    assert response.get_json() == task
    assert_json_error(client.get(task_url(99999)), 404)
    assert_json_error(client.get(project_tasks_url(99999)), 404)


def test_task_list_is_unbounded_and_rejects_parameters(client):
    project = create_project(client, "Project")
    for index in range(201):
        create_task(client, project["id"], title=f"Task {index}")
    listed = items(client.get(project_tasks_url(project["id"])))
    assert len(listed) == 201
    for parameter in ("state", "owner_session_id", "limit", "offset"):
        assert_json_error(client.get(f"{project_tasks_url(project['id'])}?{parameter}=todo"), 400)


def test_unowned_todo_task_can_be_edited_without_session(client):
    project = create_project(client, "Project")
    task = create_task(client, project["id"])
    response = client.patch(task_url(task["id"]), json={"title": "Renamed", "description": "Changed"})
    assert response.status_code == 200
    updated = response.get_json()
    assert updated["title"] == "Renamed"
    assert updated["description"] == "Changed"
    events = items(client.get(events_url(task["id"])))
    assert [event["event_type"] for event in events] == ["creation", "update"]


def test_task_patch_rejects_empty_unknown_and_state_fields(client):
    project = create_project(client, "Project")
    task = create_task(client, project["id"])
    assert_json_error(client.patch(task_url(task["id"]), json={}), 400)
    assert_json_error(client.patch(task_url(task["id"]), json={"unknown": 1}), 400)
    assert_json_error(client.patch(task_url(task["id"]), json={"state": "done"}), 400)
    assert_json_error(client.patch(task_url(task["id"]), json={"owner_session_id": "agent"}), 400)


def test_owner_can_edit_active_task_but_other_sessions_cannot(client):
    project = create_project(client, "Project")
    task = create_task(client, project["id"])
    claim(client, task["id"], "owner")
    response = client.patch(task_url(task["id"]), json={"title": "Owner edit", "session_id": "owner"})
    assert response.status_code == 200
    assert_json_error(
        client.patch(task_url(task["id"]), json={"title": "Other edit", "session_id": "other"}),
        403,
    )
    assert_json_error(client.patch(task_url(task["id"]), json={"title": "No session"}), 403)


def test_done_task_cannot_be_edited(client):
    project = create_project(client, "Project")
    task = create_task(client, project["id"])
    claim(client, task["id"], "owner")
    complete(client, task["id"], "owner")
    assert_json_error(client.patch(task_url(task["id"]), json={"title": "Late edit"}), 409)


def test_task_delete_requires_confirmation_and_removes_todo_task(client):
    project = create_project(client, "Project")
    task = create_task(client, project["id"])
    assert_json_error(client.delete(task_url(task["id"]), json={}), 400)
    response = client.delete(task_url(task["id"]), json={"confirm": True})
    assert response.status_code == 204
    assert_json_error(client.get(task_url(task["id"])), 404)
    assert_json_error(client.get(events_url(task["id"])), 404)


def test_active_task_cannot_be_deleted(client):
    project = create_project(client, "Project")
    task = create_task(client, project["id"])
    claim(client, task["id"], "owner")
    assert_json_error(client.delete(task_url(task["id"]), json={"confirm": True}), 409)


def test_done_task_can_be_deleted_and_project_deletion_cascades(client):
    project = create_project(client, "Project")
    task = create_task(client, project["id"])
    claim(client, task["id"], "owner")
    complete(client, task["id"], "owner")
    assert client.delete(task_url(task["id"]), json={"confirm": True}).status_code == 204

    second = create_task(client, project["id"], title="Second")
    # Project deletion is the public cascade operation; the task endpoint remains stable.
    assert client.delete(f"{API}/projects/{project['id']}", json={"confirm": True}).status_code == 204
    assert_json_error(client.get(task_url(second["id"])), 404)
