from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from .helpers import (
    API,
    add_note,
    assert_json_error,
    claim,
    complete,
    create_project,
    create_task,
    events_url,
    items,
    new_client,
    release,
    reopen,
    task_url,
)


def test_claim_requires_session_and_assigns_owner(client):
    project = create_project(client, "Project")
    task = create_task(client, project["id"])
    assert_json_error(client.post(f"{API}/tasks/{task['id']}/claim", json={}), 400)
    claimed = claim(client, task["id"], "worker-a")
    assert claimed["state"] == "in_progress"
    assert claimed["owner_session_id"] == "worker-a"
    assert claimed["claimed_at"]


def test_claim_missing_or_unavailable_task_returns_expected_errors(client):
    assert_json_error(client.post(f"{API}/tasks/99999/claim", json={"session_id": "a"}), 404)
    project = create_project(client, "Project")
    task = create_task(client, project["id"])
    claim(client, task["id"], "owner")
    assert_json_error(client.post(f"{API}/tasks/{task['id']}/claim", json={"session_id": "other"}), 409)
    complete(client, task["id"], "owner")
    assert_json_error(client.post(f"{API}/tasks/{task['id']}/claim", json={"session_id": "other"}), 409)


def test_release_requires_owner_and_clears_claim(client):
    project = create_project(client, "Project")
    task = create_task(client, project["id"])
    claim(client, task["id"], "owner")
    assert_json_error(client.post(f"{API}/tasks/{task['id']}/release", json={}), 400)
    assert_json_error(client.post(f"{API}/tasks/{task['id']}/release", json={"session_id": "other"}), 403)
    released = release(client, task["id"], "owner")
    assert released["state"] == "todo"
    assert released["owner_session_id"] is None
    assert released["claimed_at"] is None
    assert_json_error(client.post(f"{API}/tasks/{task['id']}/release", json={"session_id": "owner"}), 409)


def test_release_done_task_returns_conflict(client):
    project = create_project(client, "Project")
    task = create_task(client, project["id"])
    claim(client, task["id"], "owner")
    complete(client, task["id"], "owner")
    assert_json_error(client.post(f"{API}/tasks/{task['id']}/release", json={"session_id": "owner"}), 409)


def test_completion_requires_owner_and_preserves_historical_claim(client):
    project = create_project(client, "Project")
    task = create_task(client, project["id"])
    claim(client, task["id"], "owner")
    before = client.get(task_url(task["id"])).get_json()
    assert_json_error(client.post(f"{API}/tasks/{task['id']}/complete", json={}), 400)
    assert_json_error(client.post(f"{API}/tasks/{task['id']}/complete", json={"session_id": "other"}), 403)
    done = complete(client, task["id"], "owner")
    assert done["state"] == "done"
    assert done["owner_session_id"] == "owner"
    assert done["claimed_at"] == before["claimed_at"]
    assert_json_error(client.post(f"{API}/tasks/{task['id']}/complete", json={"session_id": "owner"}), 409)


def test_completion_of_todo_returns_conflict(client):
    project = create_project(client, "Project")
    task = create_task(client, project["id"])
    assert_json_error(client.post(f"{API}/tasks/{task['id']}/complete", json={"session_id": "owner"}), 409)


def test_reopen_done_task_clears_owner_and_accepts_optional_event_session(client):
    project = create_project(client, "Project")
    task = create_task(client, project["id"])
    claim(client, task["id"], "owner")
    complete(client, task["id"], "owner")
    reopened = reopen(client, task["id"], "reopener")
    assert reopened["state"] == "todo"
    assert reopened["owner_session_id"] is None
    assert reopened["claimed_at"] is None
    events = items(client.get(events_url(task["id"])))
    assert events[-1]["event_type"] == "reopen"
    assert events[-1]["session_id"] == "reopener"
    assert_json_error(client.post(f"{API}/tasks/{task['id']}/reopen", json={}), 409)
    claim(client, task["id"], "new-owner")
    assert_json_error(client.post(f"{API}/tasks/{task['id']}/reopen", json={}), 409)


def test_notes_are_optional_session_events_in_every_task_state(client):
    project = create_project(client, "Project")
    todo = create_task(client, project["id"], title="Todo")
    active = create_task(client, project["id"], title="Active")
    done = create_task(client, project["id"], title="Done")
    claim(client, active["id"], "owner")
    claim(client, done["id"], "owner")
    complete(client, done["id"], "owner")
    add_note(client, todo["id"], "todo note")
    add_note(client, active["id"], "active note", "agent")
    add_note(client, done["id"], "done note")
    assert_json_error(client.post(f"{API}/tasks/{todo['id']}/notes", json={"text": "  "}), 400)
    assert_json_error(client.post(f"{API}/tasks/{todo['id']}/notes", json={"text": "x" * 10001}), 400)
    assert_json_error(client.post(f"{API}/tasks/99999/notes", json={"text": "missing"}), 404)
    assert client.get(task_url(active["id"])).get_json()["owner_session_id"] == "owner"
    events = items(client.get(events_url(active["id"])))
    assert events[-1]["event_type"] == "note"
    assert events[-1]["session_id"] == "agent"


def test_event_history_is_ordered_and_contains_complete_lifecycle(client):
    project = create_project(client, "Project")
    task = create_task(client, project["id"])
    claim(client, task["id"], "owner")
    release(client, task["id"], "owner")
    claim(client, task["id"], "owner")
    complete(client, task["id"], "owner")
    reopen(client, task["id"])
    events = items(client.get(events_url(task["id"])))
    assert [event["event_type"] for event in events] == [
        "creation", "claim", "release", "claim", "completion", "reopen"
    ]
    assert [event["id"] for event in events] == sorted(event["id"] for event in events)
    assert_json_error(client.get(events_url(99999)), 404)


def test_concurrent_claim_has_one_winner_and_one_claim_event(app_factory, database_path):
    setup = new_client(app_factory, database_path)
    project = create_project(setup, "Concurrency")
    task = create_task(setup, project["id"])
    barrier = Barrier(2)

    def claim_once(session_id):
        local = new_client(app_factory, database_path)
        barrier.wait()
        response = local.post(
            f"{API}/tasks/{task['id']}/claim", json={"session_id": session_id}
        )
        return response.status_code, response.get_json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(claim_once, ["worker-a", "worker-b"]))
    assert sorted(result[0] for result in results) == [200, 409]
    current = setup.get(task_url(task["id"])).get_json()
    winner = next(result[1] for result in results if result[0] == 200)
    assert current["owner_session_id"] == winner["owner_session_id"]
    events = items(setup.get(events_url(task["id"])))
    assert [event["event_type"] for event in events].count("claim") == 1


def test_persistence_survives_recreating_flask_app(app_factory, database_path):
    first = new_client(app_factory, database_path)
    project = create_project(first, "Persistent")
    task = create_task(first, project["id"], session_id="creator")
    add_note(first, task["id"], "Keep this note")
    claim(first, task["id"], "owner")
    second = new_client(app_factory, database_path)
    persisted_project = second.get(f"{API}/projects/{project['id']}").get_json()
    persisted_task = second.get(task_url(task["id"])).get_json()
    assert persisted_project["name"] == "Persistent"
    assert persisted_task["state"] == "in_progress"
    assert persisted_task["owner_session_id"] == "owner"
    assert len(items(second.get(events_url(task["id"])))) == 3
