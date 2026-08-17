from openapi_spec_validator import validate

from .helpers import (
    API,
    assert_json_error,
    claim,
    complete,
    create_project,
    create_task,
    items,
    project_tasks_url,
    project_url,
)


def test_fresh_database_has_no_projects(client):
    assert items(client.get(f"{API}/projects")) == []


def test_health_reports_schema_version_one(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"
    assert response.get_json()["schema_version"] == 1


def test_api_root_returns_version_and_discovery_links(client):
    response = client.get(API)
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["version"]
    assert payload["links"]["projects"].endswith("/projects")
    assert payload["links"]["openapi"].endswith("/openapi.json")


def test_openapi_is_valid_and_documents_every_required_operation(client):
    response = client.get(f"{API}/openapi.json")
    assert response.status_code == 200
    document = response.get_json()
    validate(document)
    assert document["openapi"].startswith("3.1.")
    expected = {
        ("/health", "get"),
        (API, "get"),
        (f"{API}/openapi.json", "get"),
        (f"{API}/projects", "get"),
        (f"{API}/projects", "post"),
        (f"{API}/projects/{{project_id}}", "get"),
        (f"{API}/projects/{{project_id}}", "patch"),
        (f"{API}/projects/{{project_id}}", "delete"),
        (f"{API}/projects/{{project_id}}/tasks", "get"),
        (f"{API}/projects/{{project_id}}/tasks", "post"),
        (f"{API}/tasks/{{task_id}}", "get"),
        (f"{API}/tasks/{{task_id}}", "patch"),
        (f"{API}/tasks/{{task_id}}", "delete"),
        (f"{API}/tasks/{{task_id}}/claim", "post"),
        (f"{API}/tasks/{{task_id}}/release", "post"),
        (f"{API}/tasks/{{task_id}}/complete", "post"),
        (f"{API}/tasks/{{task_id}}/reopen", "post"),
        (f"{API}/tasks/{{task_id}}/notes", "post"),
        (f"{API}/tasks/{{task_id}}/events", "get"),
    }
    documented = {
        (path, method)
        for path, path_item in document["paths"].items()
        for method in path_item
        if method in {"get", "post", "patch", "delete"}
    }
    assert expected <= documented
    for schema_name in ("Project", "Task", "TaskEvent", "Error"):
        assert schema_name in document["components"]["schemas"]


def test_unknown_route_returns_json_404(client):
    assert_json_error(client.get(f"{API}/missing"), 404)


def test_unsupported_method_returns_json_405(client):
    assert_json_error(client.put(f"{API}/projects"), 405)


def test_malformed_json_returns_400(client):
    response = client.post(
        f"{API}/projects", data='{"name":', content_type="application/json"
    )
    assert_json_error(response, 400)


def test_missing_json_content_type_returns_415(client):
    assert_json_error(client.post(f"{API}/projects", data='{"name":"x"}'), 415)


def test_oversized_request_returns_413(client):
    response = client.post(
        f"{API}/projects",
        json={"name": "x" * 2_000_000},
    )
    assert_json_error(response, 413)


def test_unknown_body_field_returns_400(client):
    assert_json_error(client.post(f"{API}/projects", json={"name": "x", "extra": 1}), 400)


def test_list_query_parameters_are_rejected(client):
    project = create_project(client, "Project")
    assert_json_error(client.get(f"{API}/projects?limit=10"), 400)
    assert_json_error(client.get(f"{project_tasks_url(project['id'])}?offset=1"), 400)


def test_create_project_returns_complete_entity(client):
    project = create_project(client, "Agent Board")
    assert project["id"] > 0
    assert project["name"] == "Agent Board"
    assert "created_at" in project
    assert "updated_at" in project


def test_project_name_validation(client):
    assert_json_error(client.post(f"{API}/projects", json={}), 400)
    assert_json_error(client.post(f"{API}/projects", json={"name": "  "}), 400)
    assert_json_error(client.post(f"{API}/projects", json={"name": "x" * 201}), 400)


def test_get_project_and_missing_project(client):
    project = create_project(client, "Frontend")
    response = client.get(project_url(project["id"]))
    assert response.status_code == 200
    assert response.get_json() == project
    assert_json_error(client.get(project_url(99999)), 404)


def test_patch_project_updates_name_and_timestamp(client):
    project = create_project(client, "Old name")
    response = client.patch(project_url(project["id"]), json={"name": "New name"})
    assert response.status_code == 200
    updated = response.get_json()
    assert updated["name"] == "New name"
    assert updated["updated_at"] >= project["updated_at"]


def test_project_patch_requires_known_mutable_fields(client):
    project = create_project(client, "Project")
    assert_json_error(client.patch(project_url(project["id"]), json={}), 400)
    assert_json_error(client.patch(project_url(project["id"]), json={"unknown": 1}), 400)


def test_project_list_is_in_generated_id_order(client):
    first = create_project(client, "First")
    second = create_project(client, "Second")
    assert [p["id"] for p in items(client.get(f"{API}/projects"))] == [first["id"], second["id"]]


def test_project_list_includes_todo_and_active_task_counts(client):
    first = create_project(client, "First")
    second = create_project(client, "Second")
    create_task(client, first["id"], "Todo")
    active = create_task(client, first["id"], "Active")
    done = create_task(client, first["id"], "Done")
    claim(client, active["id"], "active-owner")
    claim(client, done["id"], "done-owner")
    complete(client, done["id"], "done-owner")

    projects = items(client.get(f"{API}/projects"))

    counts = [(project["todo_count"], project["active_task_count"]) for project in projects]
    assert counts == [(1, 1), (0, 0)]


def test_project_delete_requires_confirmation_and_respects_active_tasks(client):
    project = create_project(client, "Project")
    assert_json_error(client.delete(project_url(project["id"]), json={}), 400)
    assert client.delete(project_url(project["id"]), json={"confirm": True}).status_code == 204
    assert_json_error(client.get(project_url(project["id"])), 404)


def test_project_with_active_task_cannot_be_deleted(client):
    project = create_project(client, "Project")
    response = client.post(project_tasks_url(project["id"]), json={"title": "Work"})
    assert response.status_code == 201
    claim(client, response.get_json()["id"], "owner")
    assert_json_error(client.delete(project_url(project["id"]), json={"confirm": True}), 409)
