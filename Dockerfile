FROM python:3.13-alpine

COPY --from=ghcr.io/astral-sh/uv:0.6.9 /uv /uvx /bin/

WORKDIR /opt/agent_board

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY src ./src
COPY docker/entrypoint.sh ./docker/entrypoint.sh
RUN chmod +x /opt/agent_board/docker/entrypoint.sh

ENV AGENT_BOARD_DB_PATH=/var/lib/agent_board/agent_board.db
ENV PYTHONPATH=/opt/agent_board/src

VOLUME ["/var/lib/agent_board"]

EXPOSE 8080

ENTRYPOINT ["/opt/agent_board/docker/entrypoint.sh"]
CMD ["uv", "run", "--frozen", "--no-dev", "flask", "--app", "agent_board:create_app", "run", "--host=0.0.0.0", "--port=8080"]
