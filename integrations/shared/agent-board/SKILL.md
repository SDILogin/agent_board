---
name: agent-board
description: Coordinate coding work through the Agent Board REST API. Use when an agent must inspect projects or tasks, take or claim backlog work, record implementation notes, release blocked work, complete a task, or create Agent Board projects and tasks.
---

# Agent Board

Use the local HTTP API at `http://localhost:8080`. Use direct `curl` requests; Agent Board has no CLI and stores no implicit agent context.

## Rules

- Treat the API as the only source of task state. Never read or edit the SQLite database.
- Provide every project ID, task ID, and session ID explicitly. Never infer ownership.
- Use one stable, non-empty session ID for the full implementation attempt.
- Claim only work that can be started immediately. Taking a task means claiming it and continuing its implementation, not stopping after the claim.
- Inspect a task and its event history before changing code.
- Keep lifecycle changes and progress notes in Agent Board. Do not create local context files.
- If a claim returns `409`, refresh the task list and choose other available work.
- Use the owning session for edits, release, and completion of an `in_progress` task.
- Act as the coordinator for the task. Own its board session, verification, commit, and lifecycle.
- Delegate bounded implementation work to one or more executor subagents. Executors must not claim, transition, release, or complete the task, and must not commit.
- Prefer exactly one final commit per task. Do not make intermediate or partial commits. Preserve unrelated user changes and exclude them from the task commit.

## Coordinator workflow

1. Verify the service:

   ```bash
   curl --fail-with-body --silent --show-error http://localhost:8080/health
   ```

2. Discover explicit IDs:

   ```bash
   curl --fail-with-body --silent --show-error http://localhost:8080/api/agent_board/projects
   curl --fail-with-body --silent --show-error http://localhost:8080/api/agent_board/projects/PROJECT_ID/tasks
   ```

3. Inspect the chosen task and its history:

   ```bash
   curl --fail-with-body --silent --show-error http://localhost:8080/api/agent_board/tasks/TASK_ID
   curl --fail-with-body --silent --show-error http://localhost:8080/api/agent_board/tasks/TASK_ID/events
   ```

4. Claim the `todo` task atomically:

   ```bash
   curl --fail-with-body --silent --show-error \
     --request POST \
     --header 'Content-Type: application/json' \
     --data '{"session_id":"SESSION_ID"}' \
     http://localhost:8080/api/agent_board/tasks/TASK_ID/claim
   ```

5. Record the start, then delegate bounded implementation to executor subagents. Give each executor the task requirements, owned files or subsystem, and verification expectations. Keep board API calls and commits with the coordinator.

6. Review the executor results, inspect the task-scoped diff, and run appropriate verification. Preserve all unrelated user changes. If verification fails, send the concrete failures back to the same executor, let it correct its work, and verify again. Repeat until verification passes or user direction is required.

7. After verification passes, create the task's single final commit containing only task-related changes. Confirm the commit succeeded before completing the task. If the task legitimately produces no repository changes, skip the commit, record why no commit was needed, and proceed after verification.

8. Record the verified result and final commit hash, then complete the task with the owning session. Never mark a change-producing task done before its commit succeeds.

   ```bash
   curl --fail-with-body --silent --show-error \
     --request POST \
     --header 'Content-Type: application/json' \
     --data '{"session_id":"SESSION_ID","text":"Verified implementation and committed as COMMIT_HASH."}' \
     http://localhost:8080/api/agent_board/tasks/TASK_ID/notes

   curl --fail-with-body --silent --show-error \
     --request POST \
     --header 'Content-Type: application/json' \
     --data '{"session_id":"SESSION_ID"}' \
     http://localhost:8080/api/agent_board/tasks/TASK_ID/complete
   ```

Record other durable progress or decisions with the same owning session:

```bash
curl --fail-with-body --silent --show-error \
  --request POST \
  --header 'Content-Type: application/json' \
  --data '{"session_id":"SESSION_ID","text":"PROGRESS_NOTE"}' \
  http://localhost:8080/api/agent_board/tasks/TASK_ID/notes
```

## Important out-of-scope findings

- When an executor or coordinator finds an important issue outside the current task, do not implement it and do not silently ignore it. Require an executor to stop affected work and report the finding to the coordinator.
- As coordinator, report the evidence, impact, and realistic options to the user. Ask whether to include the finding in the current task or create a future Agent Board task.
- Pause work affected by the finding. Continue only independent in-scope work that remains safe.
- If the finding blocks the current task, keep the task `in_progress` and request direction. Do not release or complete it unless the user chooses that lifecycle action.
- If the user includes the finding now, update the delegated scope and keep it in the same final task commit.
- Create a future task only after the user chooses that option. Give it a realistic title and description with the observed evidence and expected outcome, and use the generated task ID returned by the API.

If the user decides to release blocked work, first add a note explaining the decision, then release with the owning session:

```bash
curl --fail-with-body --silent --show-error \
  --request POST \
  --header 'Content-Type: application/json' \
  --data '{"session_id":"SESSION_ID"}' \
  http://localhost:8080/api/agent_board/tasks/TASK_ID/release
```

## Other operations

Create a project and use the returned generated ID:

```bash
curl --fail-with-body --silent --show-error \
  --request POST \
  --header 'Content-Type: application/json' \
  --data '{"name":"PROJECT_NAME"}' \
  http://localhost:8080/api/agent_board/projects
```

Create an unowned `todo` task and use the returned generated ID:

```bash
curl --fail-with-body --silent --show-error \
  --request POST \
  --header 'Content-Type: application/json' \
  --data '{"title":"TASK_TITLE","description":"TASK_DESCRIPTION"}' \
  http://localhost:8080/api/agent_board/projects/PROJECT_ID/tasks
```

For editing, reopening, deletion, validation limits, and error schemas, read the live contract:

```bash
curl --fail-with-body --silent --show-error http://localhost:8080/api/agent_board/openapi.json
```
