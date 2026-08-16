import os
from pathlib import Path

from flask import Flask, jsonify
from werkzeug.exceptions import BadRequest, HTTPException, RequestEntityTooLarge, UnsupportedMediaType

from .db import close_db, init_db


def create_app(test_config=None):
    app = Flask(__name__)
    default_path = os.environ.get(
        "AGENT_BOARD_DB_PATH", "/var/lib/agent_board/agent_board.db"
    )
    app.config.from_mapping(
        DATABASE_PATH=default_path,
        OPENAPI_PATH=Path(__file__).with_name("openapi.json"),
        MAX_CONTENT_LENGTH=1_048_576,
    )
    if test_config:
        app.config.update(test_config)

    init_db(app.config["DATABASE_PATH"])
    app.teardown_appcontext(close_db)

    from .api import api_bp
    from .web import web_bp

    app.register_blueprint(api_bp)
    app.register_blueprint(web_bp)

    @app.get("/health")
    def health():
        return {"status": "ok", "schema_version": 1}

    @app.errorhandler(RequestEntityTooLarge)
    def request_too_large(_error):
        return jsonify(error={"code": "request_too_large", "message": "Request body is too large"}), 413

    @app.errorhandler(UnsupportedMediaType)
    def unsupported_media_type(_error):
        return jsonify(error={"code": "unsupported_media_type", "message": "Content-Type must be application/json"}), 415

    @app.errorhandler(BadRequest)
    def bad_request(_error):
        return jsonify(error={"code": "bad_request", "message": "Request is invalid"}), 400

    @app.errorhandler(HTTPException)
    def http_error(error):
        return jsonify(error={"code": error.name.lower().replace(" ", "_"), "message": error.description}), error.code

    return app
