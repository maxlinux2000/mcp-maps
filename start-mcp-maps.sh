#!/bin/sh
# start-mcp-maps.sh: arranca el servidor de mapas en primer plano (lo lanza KASAII)
cd "$(dirname "$0")" || exit 1
exec ./.venv/bin/python -X utf8 server/mcp_server.py "$@"
