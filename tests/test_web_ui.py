"""Browser-level checks for the read-only board."""

import json
import threading

import pytest
from playwright.sync_api import APIRequestContext, Page, expect
from werkzeug.serving import make_server

from agent_board import create_app


@pytest.fixture
def ui_server(tmp_path):
    app = create_app({"TESTING": True, "DATABASE_PATH": str(tmp_path / "ui.sqlite3")})
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"
    try:
        yield base_url
    finally:
        server.shutdown()
        thread.join(timeout=5)


@pytest.fixture
def api_request(playwright, ui_server):
    context = playwright.request.new_context(base_url=ui_server)
    try:
        yield context
    finally:
        context.dispose()


def request_json(api: APIRequestContext, method: str, path: str, body=None):
    options = {"method": method}
    if body is not None:
        options["data"] = json.dumps(body)
        options["headers"] = {"Content-Type": "application/json"}
    response = api.fetch(path, **options)
    assert response.ok, response.text()
    return response.json()


def create_project(api, name):
    return request_json(api, "POST", "/api/agent_board/projects", {"name": name})


def create_task(api, project_id, title, description=""):
    return request_json(
        api,
        "POST",
        f"/api/agent_board/projects/{project_id}/tasks",
        {"title": title, "description": description},
    )


def claim(api, task_id, session_id):
    return request_json(api, "POST", f"/api/agent_board/tasks/{task_id}/claim", {"session_id": session_id})


def complete(api, task_id, session_id):
    return request_json(api, "POST", f"/api/agent_board/tasks/{task_id}/complete", {"session_id": session_id})


def add_note(api, task_id, text, session_id=None):
    body = {"text": text}
    if session_id:
        body["session_id"] = session_id
    return request_json(api, "POST", f"/api/agent_board/tasks/{task_id}/notes", body)


def goto_board(page: Page, ui_server):
    page.goto(f"{ui_server}/")
    expect(page.locator("h1")).to_have_text("Agent Board")


def test_empty_database_shows_no_projects(page, ui_server):
    goto_board(page, ui_server)
    expect(page.locator("#empty-state")).to_be_visible()
    expect(page.locator("#board")).to_be_hidden()


def test_projects_and_tasks_render_in_state_columns(page, api_request, ui_server):
    frontend = create_project(api_request, "Frontend")
    create_project(api_request, "Backend")
    todo = create_task(api_request, frontend["id"], "Todo task")
    active = create_task(api_request, frontend["id"], "Active task")
    done = create_task(api_request, frontend["id"], "Done task")
    claim(api_request, active["id"], "agent-active")
    claim(api_request, done["id"], "agent-done")
    complete(api_request, done["id"], "agent-done")

    goto_board(page, ui_server)
    expect(page.locator("#project-select option")).to_have_count(2)
    expect(page.locator("#project-select")).to_have_value(str(frontend["id"]))
    expect(page.locator("#todo-list [data-task-id]")).to_have_attribute("data-task-id", str(todo["id"]))
    expect(page.locator("#in-progress-list [data-task-id]")).to_have_attribute("data-task-id", str(active["id"]))
    expect(page.locator("#done-list [data-task-id]")).to_have_attribute("data-task-id", str(done["id"]))
    expect(page.locator("#in-progress-list .task-owner")).to_contain_text("agent-active")
    expect(page.locator("#done-list .task-owner")).to_contain_text("agent-done")
    expect(page.locator("#todo-list .task-owner")).to_contain_text("Unassigned")


def test_project_switch_replaces_board(page, api_request, ui_server):
    first = create_project(api_request, "First")
    second = create_project(api_request, "Second")
    create_task(api_request, first["id"], "First task")
    create_task(api_request, second["id"], "Second task")
    goto_board(page, ui_server)
    page.select_option("#project-select", str(second["id"]))
    expect(page.locator("#todo-list")).to_contain_text("Second task")
    expect(page.locator("#todo-list")).not_to_contain_text("First task")


def test_task_dialog_shows_description_and_event_history(page, api_request, ui_server):
    project = create_project(api_request, "Frontend")
    task = create_task(api_request, project["id"], "Inspect details", "A full task description.")
    claim(api_request, task["id"], "agent-details")
    add_note(api_request, task["id"], "Agent note", "agent-details")
    goto_board(page, ui_server)
    page.locator(f'[data-task-id="{task["id"]}"]').click()
    expect(page.locator("#task-dialog")).to_be_visible()
    expect(page.locator("#dialog-description")).to_have_text("A full task description.")
    expect(page.locator("#dialog-metadata")).to_contain_text("agent-details")
    expect(page.locator("#event-list")).to_contain_text("creation")
    expect(page.locator("#event-list")).to_contain_text("claim")
    expect(page.locator("#event-list")).to_contain_text("Agent note")


def test_keyboard_opens_and_closes_task_dialog(page, api_request, ui_server):
    project = create_project(api_request, "Keyboard")
    task = create_task(api_request, project["id"], "Keyboard task")
    goto_board(page, ui_server)
    card = page.locator(f'[data-task-id="{task["id"]}"]')
    card.focus()
    card.press("Enter")
    expect(page.locator("#task-dialog")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#task-dialog")).to_be_hidden()


def test_manual_refresh_and_polling_reflect_agent_changes(page, api_request, ui_server):
    project = create_project(api_request, "Updates")
    task = create_task(api_request, project["id"], "Agent-managed task")
    goto_board(page, ui_server)
    claim(api_request, task["id"], "agent-poll")
    page.locator("#refresh-button").click()
    expect(page.locator("#in-progress-list")).to_contain_text("Agent-managed task")
    request_json(api_request, "POST", f"/api/agent_board/tasks/{task['id']}/release", {"session_id": "agent-poll"})
    expect(page.locator("#todo-list")).to_contain_text("Agent-managed task", timeout=7000)
    claim(api_request, task["id"], "agent-poll")
    expect(page.locator("#in-progress-list")).to_contain_text("Agent-managed task", timeout=7000)


def test_polling_discovers_new_project_and_task(page, api_request, ui_server):
    first = create_project(api_request, "Initial")
    goto_board(page, ui_server)
    second = create_project(api_request, "Discovered")
    create_task(api_request, second["id"], "Discovered task")
    expect(page.locator("#project-select option")).to_have_count(2, timeout=7000)
    page.select_option("#project-select", str(second["id"]))
    expect(page.locator("#todo-list")).to_contain_text("Discovered task")
    assert first["id"] != second["id"]


def test_deleted_open_task_closes_dialog(page, api_request, ui_server):
    project = create_project(api_request, "Cleanup")
    task = create_task(api_request, project["id"], "Temporary task")
    goto_board(page, ui_server)
    page.locator(f'[data-task-id="{task["id"]}"]').click()
    expect(page.locator("#task-dialog")).to_be_visible()
    response = api_request.delete(f"/api/agent_board/tasks/{task['id']}", data=json.dumps({"confirm": True}), headers={"Content-Type": "application/json"})
    assert response.ok
    expect(page.locator("#task-dialog")).to_be_hidden(timeout=7000)


def test_deleted_selected_project_selects_next_project(page, api_request, ui_server):
    first = create_project(api_request, "First")
    second = create_project(api_request, "Second")
    create_task(api_request, first["id"], "First task")
    create_task(api_request, second["id"], "Second task")
    goto_board(page, ui_server)
    response = api_request.delete(
        f"/api/agent_board/projects/{first['id']}",
        data=json.dumps({"confirm": True}),
        headers={"Content-Type": "application/json"},
    )
    assert response.ok
    expect(page.locator("#project-select")).to_have_value(str(second["id"]), timeout=7000)
    expect(page.locator("#todo-list")).to_contain_text("Second task")


def test_failed_refresh_keeps_board_and_retry_recovers(page, api_request, ui_server):
    project = create_project(api_request, "Resilience")
    create_task(api_request, project["id"], "Keep this card")
    goto_board(page, ui_server)
    endpoint = f"**/api/agent_board/projects/{project['id']}/tasks"
    failed = {"value": True}

    def intercept(route):
        if failed["value"]:
            failed["value"] = False
            route.fulfill(status=503, content_type="application/json", body=json.dumps({"error": {"message": "temporary failure"}}))
        else:
            route.continue_()

    page.route(endpoint, intercept)
    page.locator("#refresh-button").click()
    expect(page.locator("#status-banner")).to_be_visible()
    expect(page.locator("#todo-list")).to_contain_text("Keep this card")
    page.locator("#retry-button").click()
    expect(page.locator("#status-banner")).to_be_hidden()


def test_browser_only_uses_get_requests(page, api_request, ui_server):
    project = create_project(api_request, "Read only")
    create_task(api_request, project["id"], "Inspect only")
    methods = []
    page.on("request", lambda request: methods.append(request.method) if "/api/agent_board/" in request.url else None)
    goto_board(page, ui_server)
    page.locator(f'[data-task-id="{1}"]').click()
    page.locator("#dialog-close").click()
    assert methods
    assert set(methods) == {"GET"}


def test_narrow_view_keeps_board_scrollable_and_dialog_usable(page, api_request, ui_server):
    project = create_project(api_request, "Mobile")
    task = create_task(api_request, project["id"], "Mobile task")
    page.set_viewport_size({"width": 390, "height": 844})
    goto_board(page, ui_server)
    board = page.locator("#board")
    assert board.evaluate("element => element.scrollWidth > element.clientWidth")
    page.locator(f'[data-task-id="{task["id"]}"]').click()
    expect(page.locator("#task-dialog")).to_be_visible()
