from pathlib import Path

import pytest

from agent_board import create_app


@pytest.fixture
def database_path(tmp_path: Path) -> Path:
    """A unique, initially nonexistent SQLite database for this test."""
    return tmp_path / "fresh-test.sqlite3"


@pytest.fixture
def app(database_path: Path):
    return create_app({"TESTING": True, "DATABASE_PATH": str(database_path)})


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def app_factory():
    def factory(database_path: Path):
        return create_app({"TESTING": True, "DATABASE_PATH": str(database_path)})

    return factory
