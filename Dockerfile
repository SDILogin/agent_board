FROM alpine:3.22

RUN apk add --no-cache sqlite

WORKDIR /opt/agent_board

COPY docker/schema.sql docker/entrypoint.sh ./

RUN chmod +x /opt/agent_board/entrypoint.sh

ENV AGENT_BOARD_DB_PATH=/var/lib/agent_board/agent_board.db

VOLUME ["/var/lib/agent_board"]

ENTRYPOINT ["/opt/agent_board/entrypoint.sh"]
CMD ["tail", "-f", "/dev/null"]
