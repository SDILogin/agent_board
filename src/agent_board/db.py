import sqlite3
from pathlib import Path

from flask import current_app, g


def _schema_sql():
    return Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")


def _configure_connection(connection):
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")
    connection.execute("PRAGMA journal_mode = WAL")


def init_db(database_path):
    if database_path == ":memory:":
        connection = sqlite3.connect(database_path)
    else:
        path = Path(database_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(path)
    try:
        _configure_connection(connection)
        connection.executescript(_schema_sql())
        connection.commit()
    finally:
        connection.close()


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE_PATH"])
        _configure_connection(g.db)
    return g.db


def close_db(_error=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()
