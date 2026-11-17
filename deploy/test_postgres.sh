#!/usr/bin/env bash
# The tests of the app on PostgreSQL, the database of the deploy, in a throw-away container: before a release.
# Development and the usual tests stay on SQLite. Needs only Docker. Any argument goes to pytest:
#
#   deploy/test_postgres.sh                 every test
#   deploy/test_postgres.sh tests/test_export.py -x
set -euo pipefail
cd "$(dirname "$0")/.."
name=cybreath-test-postgres
port=55432

docker run --rm -d --name "$name" -p "127.0.0.1:$port:5432" \
    -e POSTGRES_USER=cybreath -e POSTGRES_PASSWORD=test -e POSTGRES_DB=cybreath postgres:17 >/dev/null
trap 'docker stop "$name" >/dev/null' EXIT
# Ready when it answers over the network: while it creates its database it listens only on its own socket.
until docker exec "$name" psql -U cybreath -h 127.0.0.1 -c "select 1" >/dev/null 2>&1; do sleep 1; done

# CYBREATH_DEBUG=1: the tests, not a deploy (a database of PostgreSQL alone would turn DEBUG off).
CYBREATH_DEBUG=1 POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=$port POSTGRES_PASSWORD=test \
    systemd-run --user --scope --quiet -p MemoryMax=4G .venv/bin/pytest -q -p no:cacheprovider "$@"
