"""Read-only browser board for Agent Board."""

from flask import Blueprint, render_template


web_bp = Blueprint("agent_board_web", __name__, template_folder="templates")


@web_bp.get("/")
def board():
    return render_template("board.html")
