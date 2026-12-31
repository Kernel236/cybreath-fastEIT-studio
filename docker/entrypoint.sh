#!/bin/sh
# The start of a container of the app: the checks, then its job.
#   web     the migrations, the setup code of a new installation, gunicorn
#   worker  the worker of Process, once the migrations are there
#   backup  every hour: is a backup due? (a day after the last good one: a laptop off at night still gets it)
#   other   any command (for example: python manage.py shell)
set -eu

case "${CYBREATH_DEBUG:-0}" in
    1 | true | yes | on)
        echo "CyBreath: CYBREATH_DEBUG is on. Never in an installation: remove it from the .env." >&2
        exit 1
        ;;
esac
# The data folder of this installation carries a mark (deploy/install.sh writes it). Without it, the disk of the data
# is probably not connected: better to stop than to start an empty app.
if [ ! -f /data/.cybreath ]; then
    echo "CyBreath: /data is not the data folder of this installation (it has no .cybreath)." >&2
    echo "Is its disk connected? Check CYBREATH_DATA in the .env." >&2
    exit 1
fi

wait_for_migrations() {
    until python manage.py migrate --check >/dev/null 2>&1; do
        echo "Waiting for the migrations of the web container..."
        sleep 3
    done
}

case "${1:-web}" in
    web)
        mkdir -p /data/media
        python manage.py migrate --noinput
        python manage.py first_run
        # --preload: Django and fastEIT loaded once, before the 3 processes: no slow first page for each of them.
        exec gunicorn config.wsgi:application --preload --bind 0.0.0.0:8000 --workers 3 --timeout 300 \
            --access-logfile -
        ;;
    worker)
        wait_for_migrations
        exec python manage.py db_worker --no-reload
        ;;
    backup)
        wait_for_migrations
        trap 'exit 0' TERM INT  # docker compose down: stop at once, not after the hour of sleep
        while true; do
            python manage.py backup --if-due || true  # a failure is in BackupRun, and the app shows it
            sleep 3600 &
            wait $!
        done
        ;;
    *)
        exec "$@"
        ;;
esac
