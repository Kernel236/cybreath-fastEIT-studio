#!/usr/bin/env bash
# Start the app on this laptop: the web server and the worker of Process, together. Ctrl-C stops both.
#
#   ./run.sh          http://127.0.0.1:8000
#   ./run.sh 8001     another port
#
# From this laptop only: with DEBUG on, the app must not listen on the network (that is lesson 12, with its settings).
# One worker only, one analysis at a time, within 4 GB of memory (the laptop has 15 GB). The worker does not reload
# when the code changes (a reload kills the analysis in progress): after changing the code, stop and start again.
set -euo pipefail
cd "$(dirname "$0")"
python=.venv/bin/python
port="${1:-8000}"

if [[ ! $port =~ ^[0-9]+$ ]]; then
    echo "Usage: ./run.sh [port]" >&2
    exit 1
fi
if pgrep -f "\.venv/bin/python manage\.py db_worker" >/dev/null; then  # not the worker in Docker
    echo "A worker is already running (close the terminal that started it): only one at a time." >&2
    exit 1
fi

# setsid: the worker in its own process group, so Ctrl-C reaches only the server and the worker gets one clean stop.
setsid systemd-run --user --scope --quiet -p MemoryMax=4G "$python" manage.py db_worker --no-reload &
worker=$!

stop_worker() {
    trap 'kill -TERM "$worker" 2>/dev/null' INT # Ctrl-C again: stop the analysis in progress too
    if kill -TERM "$worker" 2>/dev/null; then
        echo "Stopping the worker: it ends the analysis in progress first (Ctrl-C again to stop it now)."
        wait "$worker" 2>/dev/null || true
    fi
}
trap stop_worker EXIT

echo "The worker does not reload: after a change of the code (an update, a lesson), Ctrl-C and ./run.sh again."
# --nostatic: the static files come from config/urls.py, which tells the browser to check them again every time.
"$python" manage.py runserver --nostatic "127.0.0.1:$port"
