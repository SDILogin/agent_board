"""Browser-level checks for the read-only board."""

import json
import re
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


def expected_reference(ui_server, project, task):
    return (
        f"Agent Board task #{task['id']} (project #{project['id']}): {task['title']}\n"
        f"{ui_server}/?project_id={project['id']}&task_id={task['id']}"
    )


def test_empty_database_shows_no_projects(page, ui_server):
    goto_board(page, ui_server)
    expect(page.locator("#empty-state")).to_be_visible()
    expect(page.locator("#board")).to_be_hidden()


def test_bootstrap_assets_are_local_and_components_use_documented_classes(page, api_request, ui_server):
    project = create_project(api_request, "Bootstrap")
    task = create_task(api_request, project["id"], "Bootstrap task")
    external_requests = []
    page.on(
        "request",
        lambda request: external_requests.append(request.url)
        if request.url.startswith(("http://", "https://")) and not request.url.startswith(ui_server)
        else None,
    )

    goto_board(page, ui_server)

    expect(page.locator('link[href*="/static/vendor/bootstrap/5.3.8/"]')).to_have_count(1)
    expect(page.locator('script[src*="/static/vendor/bootstrap/5.3.8/"]')).to_have_count(1)
    expect(page.locator("#status-banner")).to_have_class(re.compile(r".*\balert\b.*"))
    expect(page.locator("#link-notice")).to_have_class(re.compile(r".*\balert\b.*"))
    expect(page.locator(f'[data-task-id="{task["id"]}"]')).to_have_class(re.compile(r".*\bcard\b.*"))
    expect(page.locator(".card-copy-button")).to_have_class(re.compile(r".*\bbtn\b.*"))
    expect(page.locator(".card-copy-button svg")).to_have_count(1)
    expect(page.locator("#task-dialog")).to_have_class(re.compile(r".*\bmodal\b.*"))
    expect(page.locator("#refresh-button")).to_have_count(0)
    expect(page.locator(".app-header .project-navigation")).to_have_count(0)
    expect(page.locator(".page-shell > #project-navigation")).to_have_count(1)
    expect(page.locator(".app-header .eyebrow")).to_have_count(0)
    assert page.locator(".page-shell > #project-navigation").evaluate(
        "element => element.compareDocumentPosition(document.querySelector('#status-banner')) & Node.DOCUMENT_POSITION_FOLLOWING"
    )
    assert external_requests == []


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
    expect(page.locator("#project-tabs [role=tab]")).to_have_count(2)
    expect(page.locator(f'[role="tab"][data-project-id="{frontend["id"]}"]')).to_have_attribute("aria-selected", "true")
    expect(page.locator("#todo-list [data-task-id]")).to_have_attribute("data-task-id", str(todo["id"]))
    expect(page.locator("#in-progress-list [data-task-id]")).to_have_attribute("data-task-id", str(active["id"]))
    expect(page.locator("#done-list [data-task-id]")).to_have_attribute("data-task-id", str(done["id"]))
    expect(page.locator("#in-progress-list .task-preview-metadata")).to_contain_text("agent-active")
    expect(page.locator("#done-list .task-preview-metadata")).to_contain_text("agent-done")
    expect(page.locator("#todo-list .task-preview-metadata")).to_contain_text("Unassigned")


def test_adaptive_task_grid_orders_states_and_uses_status_indicators(
    page, api_request, ui_server
):
    project = create_project(api_request, "Visual semantics")
    todo = create_task(api_request, project["id"], "Todo task")
    active = create_task(api_request, project["id"], "Active task")
    done = create_task(api_request, project["id"], "Done task")
    claim(api_request, active["id"], "visual-agent")
    claim(api_request, done["id"], "visual-agent")
    complete(api_request, done["id"], "visual-agent")

    page.set_viewport_size({"width": 1440, "height": 900})
    goto_board(page, ui_server)
    expect(page.locator("#board")).to_be_visible()
    expect(page.locator(".column")).to_have_count(0)
    expect(page.locator("#board .task-status-icon")).to_have_count(3)
    ordered_ids = page.locator("#board [data-task-id]").evaluate_all(
        "elements => elements.map(element => Number(element.dataset.taskId))"
    )
    assert ordered_ids == [active["id"], todo["id"], done["id"]]
    assert page.locator("#board .task-status-icon").all_text_contents() == ["", "○", "✓"]
    styles = page.evaluate(
        """() => ({
          gridColumns: getComputedStyle(document.querySelector('#board')).gridTemplateColumns,
          countBackgrounds: [...document.querySelectorAll('.count-badge')]
            .map(element => getComputedStyle(element).backgroundColor),
          iconColors: [...document.querySelectorAll('.task-status-icon')]
            .map(element => getComputedStyle(element).color),
          activeAnimation: getComputedStyle(
            document.querySelector('.task-status-icon.status-in-progress'),
            '::before',
          ).animationName,
          summaryAnimation: getComputedStyle(
            document.querySelector('.board-summary-item.status-in-progress .status-icon'),
            '::before',
          ).animationName,
        })"""
    )
    assert len(styles["gridColumns"].split()) >= 3
    assert len(set(styles["countBackgrounds"])) == 1
    assert len(set(styles["iconColors"])) == 3
    assert styles["activeAnimation"] == "status-spin"
    assert styles["summaryAnimation"] == "none"
    page.set_viewport_size({"width": 700, "height": 844})
    assert len(page.evaluate("getComputedStyle(document.querySelector('#board')).gridTemplateColumns.split(' ')")) == 2
    page.set_viewport_size({"width": 390, "height": 844})
    assert len(page.evaluate("getComputedStyle(document.querySelector('#board')).gridTemplateColumns.split(' ')")) == 1
    expect(page.locator(".brand-mark")).to_have_count(0)
    expect(page.locator(".brand-accent")).to_be_visible()


def test_task_cards_are_compact_and_preview_description_on_hover_and_focus(
    page, api_request, ui_server
):
    project = create_project(api_request, "Compact cards")
    first = create_task(
        api_request,
        project["id"],
        "A concise dashboard title",
        "Full description shown only in the preview and details modal.",
    )
    for index in range(7):
        create_task(api_request, project["id"], f"Additional compact task {index}")

    page.set_viewport_size({"width": 1440, "height": 900})
    goto_board(page, ui_server)
    cards = page.locator("#todo-list .task-card-shell")
    expect(cards).to_have_count(8)
    assert max(cards.evaluate_all("elements => elements.map(element => element.offsetHeight)")) <= 42
    assert cards.last.bounding_box()["y"] + cards.last.bounding_box()["height"] < 900

    opener = page.locator(f'[data-task-id="{first["id"]}"]')
    copy_button = cards.first.locator(".card-copy-button")
    preview = cards.first.locator(".task-preview")
    expect(opener.locator(".task-card-title")).to_have_text("A concise dashboard title")
    expect(copy_button).to_have_attribute("aria-label", re.compile(r"Copy reference for task"))
    expect(copy_button.locator("svg")).to_have_count(1)
    expect(preview).to_be_hidden()

    opener.hover()
    expect(preview).to_be_visible()
    expect(preview).to_contain_text("Full description shown only in the preview")
    assert preview.evaluate("element => getComputedStyle(element).pointerEvents") == "none"

    page.locator("h1").hover()
    expect(preview).to_be_hidden()
    opener.focus()
    expect(preview).to_be_visible()
    opener.press("Enter")
    expect(page.locator("#task-dialog")).to_be_visible()


def test_project_tabs_are_id_ordered_and_expose_selected_state(page, api_request, ui_server):
    first = create_project(api_request, "Agent Board")
    second = create_project(api_request, "Frontend")
    third = create_project(api_request, "Backend")
    create_task(api_request, first["id"], "First todo")
    create_task(api_request, first["id"], "Second todo")
    active = create_task(api_request, second["id"], "Active task")
    claim(api_request, active["id"], "active-agent")

    goto_board(page, ui_server)
    tabs = page.locator("#project-tabs [role=tab]")
    expect(tabs).to_have_text(["Agent Board · ○ 2", "Frontend · ○ 0", "Backend · ○ 0"])
    expect(tabs.nth(0)).to_have_attribute("aria-selected", "true")
    expect(tabs.nth(0)).to_have_attribute("tabindex", "0")
    expect(tabs.nth(1)).to_have_attribute("aria-selected", "false")
    expect(tabs.nth(1)).to_have_attribute("tabindex", "-1")
    expect(tabs.nth(0)).to_have_attribute("aria-label", "Agent Board · 2 pending tasks, 0 active tasks")
    expect(tabs.nth(0)).not_to_have_class(re.compile(r".*\bhas-active-tasks\b.*"))
    expect(tabs.nth(1)).to_have_attribute("aria-label", "Frontend · 0 pending tasks, 1 active task")
    expect(tabs.nth(1)).to_have_class(re.compile(r".*\bhas-active-tasks\b.*"))
    assert tabs.nth(1).evaluate("element => getComputedStyle(element).borderColor") == "rgb(189, 116, 16)"


def test_project_tabs_support_arrow_home_and_end_navigation(page, api_request, ui_server):
    first = create_project(api_request, "First")
    second = create_project(api_request, "Second")
    third = create_project(api_request, "Third")
    goto_board(page, ui_server)

    first_tab = page.locator(f'[role="tab"][data-project-id="{first["id"]}"]')
    second_tab = page.locator(f'[role="tab"][data-project-id="{second["id"]}"]')
    third_tab = page.locator(f'[role="tab"][data-project-id="{third["id"]}"]')
    first_tab.focus()
    first_tab.press("ArrowRight")
    expect(second_tab).to_be_focused()
    expect(second_tab).to_have_attribute("aria-selected", "true")
    second_tab.press("End")
    expect(third_tab).to_be_focused()
    expect(third_tab).to_have_attribute("aria-selected", "true")
    third_tab.press("Home")
    expect(first_tab).to_be_focused()
    expect(first_tab).to_have_attribute("aria-selected", "true")
    expect(page).to_have_url(f"{ui_server}/?project_id={first['id']}")


def test_project_switch_replaces_board(page, api_request, ui_server):
    first = create_project(api_request, "First")
    second = create_project(api_request, "Second")
    create_task(api_request, first["id"], "First task")
    create_task(api_request, second["id"], "Second task")
    goto_board(page, ui_server)
    page.locator(f'[role="tab"][data-project-id="{second["id"]}"]').click()
    expect(page.locator("#todo-list")).to_contain_text("Second task")
    expect(page.locator("#todo-list")).not_to_contain_text("First task")
    expect(page).to_have_url(f"{ui_server}/?project_id={second['id']}")


def test_card_copy_uses_exact_reference_without_opening_dialog(page, api_request, ui_server):
    project = create_project(api_request, "Copy")
    task = create_task(api_request, project["id"], "Copy this task")
    page.add_init_script(
        """window.__copied = [];
        Object.defineProperty(navigator, "clipboard", {
          configurable: true,
          value: {writeText: text => { window.__copied.push(text); return Promise.resolve(); }}
        });"""
    )
    goto_board(page, ui_server)
    page.locator(".card-copy-button").click()
    assert page.evaluate("window.__copied[0]") == expected_reference(ui_server, project, task)
    expect(page.locator("#copy-status")).to_have_text(f"Copied reference for task #{task['id']}.")
    expect(page.locator("#task-dialog")).to_be_hidden()


def test_dialog_copy_uses_textarea_fallback_and_reports_success(page, api_request, ui_server):
    project = create_project(api_request, "Fallback")
    task = create_task(api_request, project["id"], "Fallback copy")
    page.add_init_script(
        """window.__fallbackCopy = null;
        Object.defineProperty(navigator, "clipboard", {configurable: true, value: undefined});
        document.execCommand = command => {
          if (command !== "copy") return false;
          window.__fallbackCopy = document.querySelector("textarea").value;
          return true;
        };"""
    )
    goto_board(page, ui_server)
    page.locator(f'[data-task-id="{task["id"]}"]').click()
    page.locator("#dialog-copy").click()
    assert page.evaluate("window.__fallbackCopy") == expected_reference(ui_server, project, task)
    expect(page.locator("#copy-status")).to_have_text(f"Copied reference for task #{task['id']}.")


def test_full_deep_link_selects_project_and_opens_task(page, api_request, ui_server):
    first = create_project(api_request, "First")
    second = create_project(api_request, "Linked")
    task = create_task(api_request, second["id"], "Linked task", "Deep-linked details")
    page.goto(f"{ui_server}/?project_id={second['id']}&task_id={task['id']}")
    expect(page.locator(f'[role="tab"][data-project-id="{second["id"]}"]')).to_have_attribute("aria-selected", "true")
    expect(page.locator("#task-dialog")).to_be_visible()
    expect(page.locator("#dialog-title")).to_have_text("Linked task")
    expect(page.locator("#dialog-description")).to_have_text("Deep-linked details")
    assert first["id"] != second["id"]


def test_task_only_link_resolves_project_and_becomes_canonical(page, api_request, ui_server):
    create_project(api_request, "First")
    project = create_project(api_request, "Resolved")
    task = create_task(api_request, project["id"], "Resolve me")
    page.goto(f"{ui_server}/?task_id={task['id']}")
    expect(page.locator("#task-dialog")).to_be_visible()
    expect(page.locator(f'[role="tab"][data-project-id="{project["id"]}"]')).to_have_attribute("aria-selected", "true")
    expect(page).to_have_url(f"{ui_server}/?project_id={project['id']}&task_id={task['id']}")


def test_mismatched_project_link_is_corrected_with_notice(page, api_request, ui_server):
    wrong = create_project(api_request, "Wrong")
    actual = create_project(api_request, "Actual")
    task = create_task(api_request, actual["id"], "Correct project")
    page.goto(f"{ui_server}/?project_id={wrong['id']}&task_id={task['id']}")
    expect(page.locator(f'[role="tab"][data-project-id="{actual["id"]}"]')).to_have_attribute("aria-selected", "true")
    expect(page.locator("#task-dialog")).to_be_visible()
    expect(page).to_have_url(f"{ui_server}/?project_id={actual['id']}&task_id={task['id']}")
    expect(page.locator("#link-notice")).to_contain_text("belongs to project")


def test_closing_direct_task_link_replaces_it_with_project_link(page, api_request, ui_server):
    project = create_project(api_request, "Direct link")
    task = create_task(api_request, project["id"], "Close me")
    page.goto(f"{ui_server}/?project_id={project['id']}&task_id={task['id']}")
    expect(page.locator("#task-dialog")).to_be_visible()
    page.locator("#dialog-close").click()
    expect(page.locator("#task-dialog")).to_be_hidden()
    expect(page).to_have_url(f"{ui_server}/?project_id={project['id']}")


def test_invalid_and_missing_link_ids_are_removed_with_notice(page, api_request, ui_server):
    project = create_project(api_request, "Canonical")
    page.goto(f"{ui_server}/?project_id=invalid&task_id=-2")
    expect(page).to_have_url(f"{ui_server}/?project_id={project['id']}")
    expect(page.locator("#link-notice")).to_contain_text("project ID")
    expect(page.locator("#link-notice")).to_contain_text("task ID")
    page.goto(f"{ui_server}/?project_id={project['id']}&task_id=999999")
    expect(page).to_have_url(f"{ui_server}/?project_id={project['id']}")
    expect(page.locator("#link-notice")).to_contain_text("no longer available")


def test_back_and_forward_restore_project_and_dialog_state(page, api_request, ui_server):
    first = create_project(api_request, "First")
    second = create_project(api_request, "Second")
    create_task(api_request, first["id"], "First task")
    task = create_task(api_request, second["id"], "Second task")
    goto_board(page, ui_server)
    page.locator(f'[role="tab"][data-project-id="{second["id"]}"]').click()
    expect(page.locator("#todo-list")).to_contain_text("Second task")
    page.go_back()
    expect(page.locator(f'[role="tab"][data-project-id="{first["id"]}"]')).to_have_attribute("aria-selected", "true")
    page.go_forward()
    expect(page.locator(f'[role="tab"][data-project-id="{second["id"]}"]')).to_have_attribute("aria-selected", "true")
    page.locator(f'[data-task-id="{task["id"]}"]').click()
    expect(page.locator("#task-dialog")).to_be_visible()
    page.go_back()
    expect(page.locator("#task-dialog")).to_be_hidden()
    page.go_forward()
    expect(page.locator("#task-dialog")).to_be_visible()


def test_api_text_is_rendered_as_text(page, api_request, ui_server):
    project = create_project(api_request, "Safe text")
    task = create_task(api_request, project["id"], '<img src=x onerror="window.__unsafe=true">')
    goto_board(page, ui_server)
    expect(page.locator(f'[data-task-id="{task["id"]}"] h3')).to_contain_text("<img")
    assert page.locator(".task-card img").count() == 0
    assert page.evaluate("window.__unsafe") is None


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


def test_modal_close_restores_focus_to_opening_card(page, api_request, ui_server):
    project = create_project(api_request, "Focus")
    task = create_task(api_request, project["id"], "Focus task")
    goto_board(page, ui_server)
    card = page.locator(f'[data-task-id="{task["id"]}"]')
    card.focus()
    card.press("Enter")
    expect(page.locator("#task-dialog")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#task-dialog")).to_be_hidden()
    expect(card).to_be_focused()


def test_automatic_refresh_reflects_agent_changes(page, api_request, ui_server):
    project = create_project(api_request, "Updates")
    task = create_task(api_request, project["id"], "Agent-managed task")
    goto_board(page, ui_server)
    project_tab = page.locator(f'[role="tab"][data-project-id="{project["id"]}"]')
    expect(project_tab).to_have_text("Updates · ○ 1")
    initial_history_length = page.evaluate("history.length")
    initial_url = page.url
    claim(api_request, task["id"], "agent-poll")
    expect(page.locator("#in-progress-list")).to_contain_text("Agent-managed task", timeout=7000)
    expect(project_tab).to_have_text("Updates · ○ 0")
    expect(project_tab).to_have_class(re.compile(r".*\bhas-active-tasks\b.*"))
    assert page.evaluate("history.length") == initial_history_length
    assert page.url == initial_url
    request_json(api_request, "POST", f"/api/agent_board/tasks/{task['id']}/release", {"session_id": "agent-poll"})
    expect(page.locator("#todo-list")).to_contain_text("Agent-managed task", timeout=7000)
    expect(project_tab).to_have_text("Updates · ○ 1")
    expect(project_tab).not_to_have_class(re.compile(r".*\bhas-active-tasks\b.*"))
    claim(api_request, task["id"], "agent-poll")
    expect(page.locator("#in-progress-list")).to_contain_text("Agent-managed task", timeout=7000)
    assert page.evaluate("history.length") == initial_history_length
    assert page.url == initial_url


def test_polling_discovers_new_project_and_task(page, api_request, ui_server):
    first = create_project(api_request, "Initial")
    goto_board(page, ui_server)
    second = create_project(api_request, "Discovered")
    create_task(api_request, second["id"], "Discovered task")
    expect(page.locator("#project-tabs [role=tab]")).to_have_count(2, timeout=7000)
    expect(page.locator(f'[role="tab"][data-project-id="{first["id"]}"]')).to_have_attribute("aria-selected", "true")
    page.locator(f'[role="tab"][data-project-id="{second["id"]}"]').click()
    expect(page.locator("#todo-list")).to_contain_text("Discovered task")
    assert first["id"] != second["id"]


def test_unchanged_poll_keeps_page_position_and_existing_dom(page, api_request, ui_server):
    project = create_project(api_request, "Stable polling")
    create_project(api_request, "Stable toolbar")
    for index in range(10):
        task = create_task(api_request, project["id"], f"Completed task {index}")
        claim(api_request, task["id"], "polling-agent")
        complete(api_request, task["id"], "polling-agent")

    page.add_init_script(
        """window.__delayProjectRefresh = false;
        window.__pollStarted = false;
        const originalFetch = window.fetch.bind(window);
        window.fetch = (...args) => {
          const response = originalFetch(...args);
          if (!window.__delayProjectRefresh || !String(args[0]).endsWith('/api/agent_board/projects')) {
            return response;
          }
          window.__pollStarted = true;
          return new Promise((resolve, reject) => {
            window.setTimeout(() => response.then(resolve, reject), 700);
          });
        };"""
    )
    page.set_viewport_size({"width": 1000, "height": 600})
    goto_board(page, ui_server)
    expect(page.locator("#done-list [data-task-id]")).to_have_count(10)
    selected_tab = page.locator('#project-tabs [aria-selected="true"]')
    initial_tab_x = selected_tab.bounding_box()["x"]
    page.evaluate(
        """() => {
          window.__delayProjectRefresh = true;
          document.querySelector('#project-tabs [role=tab]').dataset.pollSentinel = 'stable';
          document.querySelector('#done-list [data-task-id]').dataset.pollSentinel = 'stable';
          document.documentElement.style.scrollBehavior = 'auto';
          document.body.style.minHeight = '3000px';
          window.scrollTo(0, document.body.scrollHeight);
        }"""
    )
    page.wait_for_timeout(100)
    initial_scroll_y = page.evaluate("window.scrollY")
    assert initial_scroll_y > 0

    page.wait_for_function("window.__pollStarted === true", timeout=7000)
    page.wait_for_timeout(1000)
    refreshed_tab_x = selected_tab.bounding_box()["x"]

    assert page.evaluate("window.scrollY") == initial_scroll_y
    assert refreshed_tab_x == pytest.approx(initial_tab_x, abs=0.5)
    expect(page.locator('#project-tabs [data-poll-sentinel="stable"]')).to_have_count(1)
    expect(page.locator('#done-list [data-poll-sentinel="stable"]')).to_have_count(1)


def test_deleted_open_task_closes_dialog(page, api_request, ui_server):
    project = create_project(api_request, "Cleanup")
    task = create_task(api_request, project["id"], "Temporary task")
    goto_board(page, ui_server)
    page.locator(f'[data-task-id="{task["id"]}"]').click()
    expect(page.locator("#task-dialog")).to_be_visible()
    response = api_request.delete(f"/api/agent_board/tasks/{task['id']}", data=json.dumps({"confirm": True}), headers={"Content-Type": "application/json"})
    assert response.ok
    expect(page.locator("#task-dialog")).to_be_hidden(timeout=7000)
    expect(page).to_have_url(f"{ui_server}/?project_id={project['id']}")
    expect(page.locator("#link-notice")).to_contain_text("no longer available")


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
    expect(page.locator(f'[role="tab"][data-project-id="{second["id"]}"]')).to_have_attribute("aria-selected", "true", timeout=7000)
    expect(page.locator("#todo-list")).to_contain_text("Second task")
    expect(page).to_have_url(f"{ui_server}/?project_id={second['id']}")
    expect(page.locator("#link-notice")).to_contain_text("no longer available")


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
    expect(page.locator("#status-banner")).to_be_visible(timeout=7000)
    expect(page.locator("#todo-list")).to_contain_text("Keep this card")
    page.locator("#retry-button").click()
    expect(page.locator("#status-banner")).to_be_hidden()


def test_browser_only_uses_get_requests(page, api_request, ui_server):
    project = create_project(api_request, "Read only")
    second = create_project(api_request, "Another project")
    create_task(api_request, project["id"], "Inspect only")
    methods = []
    page.on("request", lambda request: methods.append(request.method) if "/api/agent_board/" in request.url else None)
    goto_board(page, ui_server)
    page.locator(f'[role="tab"][data-project-id="{second["id"]}"]').click()
    page.locator(f'[role="tab"][data-project-id="{project["id"]}"]').click()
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
    grid = page.locator("#board")
    assert grid.evaluate("element => element.scrollWidth == element.clientWidth")
    assert page.evaluate("document.documentElement.scrollWidth == document.documentElement.clientWidth")
    assert not page.evaluate(
        """() => {
          const brand = document.querySelector('.brand-lockup').getBoundingClientRect();
          const updated = document.querySelector('#updated-at').getBoundingClientRect();
          return !(
            brand.right <= updated.left || updated.right <= brand.left ||
            brand.bottom <= updated.top || updated.bottom <= brand.top
          );
        }"""
    )
    page.locator(f'[data-task-id="{task["id"]}"]').click()
    expect(page.locator("#task-dialog")).to_be_visible()


def test_narrow_view_keeps_all_project_tabs_reachable(page, api_request, ui_server):
    projects = [create_project(api_request, f"Project with a long name {index}") for index in range(3)]
    page.set_viewport_size({"width": 390, "height": 844})
    goto_board(page, ui_server)
    tabs = page.locator("#project-tabs [role=tab]")
    assert page.locator("#project-tabs").evaluate("element => element.scrollWidth > element.clientWidth")
    expect(tabs).to_have_count(3)
    tabs.nth(2).click()
    expect(page).to_have_url(f"{ui_server}/?project_id={projects[2]['id']}")
