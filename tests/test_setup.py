"""Integration checks for setup and agent skill installation."""

import os
import stat
import subprocess
from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SETUP = PROJECT_ROOT / "setup.sh"
SKILL = PROJECT_ROOT / "integrations/shared/agent-board/SKILL.md"
OPENAI_METADATA = PROJECT_ROOT / "integrations/shared/agent-board/agents/openai.yaml"


def executable(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


def fake_docker(bin_dir: Path) -> None:
    executable(
        bin_dir / "docker",
        """#!/bin/sh
printf '%s\\n' "$*" >> "$AGENT_BOARD_TEST_DOCKER_LOG"
if [ "${AGENT_BOARD_TEST_DAEMON:-ok}" = "fail" ] && [ "$1" = "info" ]; then
    exit 1
fi
if [ "${AGENT_BOARD_TEST_COMPOSE:-ok}" = "fail" ] && [ "$1 $2" = "compose version" ]; then
    exit 1
fi
exit 0
""",
    )


@pytest.fixture
def setup_environment(tmp_path):
    bin_dir = tmp_path / "bin"
    user_home = tmp_path / "home"
    docker_log = tmp_path / "docker.log"
    bin_dir.mkdir()
    user_home.mkdir()
    fake_docker(bin_dir)
    environment = os.environ.copy()
    environment.update(
        {
            "AGENT_BOARD_USER_HOME": str(user_home),
            "AGENT_BOARD_TEST_DOCKER_LOG": str(docker_log),
            "PATH": f"{bin_dir}:/usr/bin:/bin",
        }
    )
    return bin_dir, user_home, docker_log, environment


def run_setup(environment):
    return subprocess.run(
        [str(SETUP)],
        cwd="/",
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )


def add_agent(bin_dir: Path, command: str) -> None:
    executable(bin_dir / command, "#!/bin/sh\nexit 0\n")


def test_agent_board_skill_defines_coordinator_executor_workflow():
    skill = SKILL.read_text(encoding="utf-8")
    ordered_steps = [
        "Claim the `todo` task atomically",
        "delegate bounded implementation to executor subagents",
        "run appropriate verification",
        "send the concrete failures back to the same executor",
        "create the task's single final commit",
        "complete the task with the owning session",
    ]
    positions = [skill.index(step) for step in ordered_steps]
    assert positions == sorted(positions)
    assert "Executors must not claim, transition, release, or complete the task" in skill
    assert "must not commit" in skill
    assert "Own its board session, verification, commit, and lifecycle" in skill


def test_agent_board_skill_guards_single_final_commit():
    skill = SKILL.read_text(encoding="utf-8")
    assert "Prefer exactly one final commit per task" in skill
    assert "Do not make intermediate or partial commits" in skill
    assert "Preserve unrelated user changes and exclude them" in skill
    assert "Never mark a change-producing task done before its commit succeeds" in skill
    assert "legitimately produces no repository changes" in skill


def test_agent_board_skill_escalates_out_of_scope_findings():
    skill = SKILL.read_text(encoding="utf-8")
    assert "do not implement it and do not silently ignore it" in skill
    assert "report the finding to the coordinator" in skill
    assert "report the evidence, impact, and realistic options to the user" in skill
    assert "include the finding in the current task or create a future Agent Board task" in skill
    assert "Pause work affected by the finding" in skill
    assert "Continue only independent in-scope work" in skill
    assert "keep the task `in_progress`" in skill
    assert "Create a future task only after the user chooses that option" in skill


def test_agent_board_skill_preserves_explicit_api_rules_and_metadata():
    skill = SKILL.read_text(encoding="utf-8")
    metadata = OPENAI_METADATA.read_text(encoding="utf-8")
    assert "Use direct `curl` requests" in skill
    assert "Provide every project ID, task ID, and session ID explicitly" in skill
    assert "Do not create local context files" in skill
    assert len(skill.splitlines()) < 500
    assert "$agent-board" in metadata
    assert "one final commit" in metadata


def test_agent_board_skill_distinguishes_sandbox_failure_from_service_failure():
    skill = SKILL.read_text(encoding="utf-8")
    ordered_checks = [
        "Verify the service",
        "Retry the same health request with host-network access",
        "docker ps --filter publish=8080",
    ]
    positions = [skill.index(check) for check in ordered_checks]
    assert positions == sorted(positions)
    assert "does not prove that Agent Board is stopped" in skill
    assert "Docker socket permission errors inside a sandbox are not evidence" in skill
    assert "The HTTP health endpoint remains authoritative" in skill
    assert "Never read the SQLite database as a fallback" in skill


def test_setup_requires_docker(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    environment = os.environ.copy()
    environment["PATH"] = f"{bin_dir}:/usr/bin:/bin"
    result = run_setup(environment)
    assert result.returncode == 1
    assert "Docker is required" in result.stderr


def test_setup_requires_running_docker_daemon(setup_environment):
    _bin_dir, _user_home, _docker_log, environment = setup_environment
    environment["AGENT_BOARD_TEST_DAEMON"] = "fail"
    result = run_setup(environment)
    assert result.returncode == 1
    assert "Docker daemon is not available" in result.stderr


def test_setup_requires_docker_compose(setup_environment):
    _bin_dir, _user_home, _docker_log, environment = setup_environment
    environment["AGENT_BOARD_TEST_COMPOSE"] = "fail"
    result = run_setup(environment)
    assert result.returncode == 1
    assert "Docker Compose is required" in result.stderr


def test_setup_starts_board_without_optional_agents(setup_environment):
    _bin_dir, user_home, docker_log, environment = setup_environment
    result = run_setup(environment)
    assert result.returncode == 0, result.stderr
    assert "No supported coding agents detected" in result.stdout
    docker_calls = docker_log.read_text(encoding="utf-8")
    assert "info" in docker_calls
    assert "compose version" in docker_calls
    assert "up --build --detach --wait" in docker_calls
    assert not (user_home / ".codex").exists()
    assert not (user_home / ".claude").exists()
    assert not (user_home / ".gemini").exists()


@pytest.mark.parametrize(
    ("command", "relative_target", "has_openai_metadata"),
    [
        ("codex", ".codex/skills/agent-board", True),
        ("claude", ".claude/skills/agent-board", False),
        ("gemini", ".gemini/skills/agent-board", False),
    ],
)
def test_setup_installs_only_detected_agent(
    setup_environment, command, relative_target, has_openai_metadata
):
    bin_dir, user_home, _docker_log, environment = setup_environment
    add_agent(bin_dir, command)
    result = run_setup(environment)
    assert result.returncode == 0, result.stderr
    target = user_home / relative_target
    assert (target / "SKILL.md").read_text(encoding="utf-8") == (
        PROJECT_ROOT / "integrations/shared/agent-board/SKILL.md"
    ).read_text(encoding="utf-8")
    assert (target / ".agent-board-managed").is_file()
    assert (target / "agents/openai.yaml").is_file() is has_openai_metadata


def test_setup_installs_all_detected_agents(setup_environment):
    bin_dir, user_home, _docker_log, environment = setup_environment
    for command in ("codex", "claude", "gemini"):
        add_agent(bin_dir, command)
    result = run_setup(environment)
    assert result.returncode == 0, result.stderr
    assert (user_home / ".codex/skills/agent-board/SKILL.md").is_file()
    assert (user_home / ".claude/skills/agent-board/SKILL.md").is_file()
    assert (user_home / ".gemini/skills/agent-board/SKILL.md").is_file()


def test_setup_updates_its_managed_install(setup_environment):
    bin_dir, user_home, _docker_log, environment = setup_environment
    add_agent(bin_dir, "codex")
    first = run_setup(environment)
    assert first.returncode == 0, first.stderr
    installed = user_home / ".codex/skills/agent-board/SKILL.md"
    installed.write_text("outdated", encoding="utf-8")
    second = run_setup(environment)
    assert second.returncode == 0, second.stderr
    assert installed.read_text(encoding="utf-8").startswith("---\nname: agent-board")


def test_setup_refuses_to_overwrite_unmanaged_skill(setup_environment):
    bin_dir, user_home, _docker_log, environment = setup_environment
    add_agent(bin_dir, "codex")
    target = user_home / ".codex/skills/agent-board"
    target.mkdir(parents=True)
    existing = target / "SKILL.md"
    existing.write_text("user-owned skill", encoding="utf-8")
    result = run_setup(environment)
    assert result.returncode == 1
    assert "Refusing to overwrite unmanaged skill" in result.stderr
    assert existing.read_text(encoding="utf-8") == "user-owned skill"


def test_setup_refuses_symbolic_link_target(setup_environment, tmp_path):
    bin_dir, user_home, _docker_log, environment = setup_environment
    add_agent(bin_dir, "codex")
    external = tmp_path / "external-skill"
    external.mkdir()
    (external / ".agent-board-managed").write_text("not ours", encoding="utf-8")
    target = user_home / ".codex/skills/agent-board"
    target.parent.mkdir(parents=True)
    target.symlink_to(external, target_is_directory=True)
    result = run_setup(environment)
    assert result.returncode == 1
    assert "Refusing to install through a symbolic link" in result.stderr
    assert not (external / "SKILL.md").exists()
