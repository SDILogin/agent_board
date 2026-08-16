import os

from .db import init_db


if __name__ == "__main__":
    init_db(os.environ.get("AGENT_BOARD_DB_PATH", "/var/lib/agent_board/agent_board.db"))
