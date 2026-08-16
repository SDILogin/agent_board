import os
from pathlib import Path

from flask import Flask

from .db import close_db, init_db


def create_app(test_config=None):
    app = Flask(__name__)
    default_path = os.environ.get(
        "AGENT_BOARD_DB_PATH", "/var/lib/agent_board/agent_board.db"
    )
    app.config.from_mapping(
        DATABASE_PATH=default_path,
        OPENAPI_PATH=Path(__file__).with_name("openapi.json"),
    )
    if test_config:
        app.config.update(test_config)

    init_db(app.config["DATABASE_PATH"])
    app.teardown_appcontext(close_db)

    from .api import api_bp

    app.register_blueprint(api_bp)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    return app
