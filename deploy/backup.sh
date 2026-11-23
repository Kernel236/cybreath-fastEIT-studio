#!/bin/bash
# A backup now, besides the one of every day: the recordings not yet in the backups, and the database
# (cybreath/backup.py says how). CyBreath must be running, with the disk of the backups connected.
set -euo pipefail
. "$(dirname "$0")/lib.sh"

need_docker
refuse_if_elsewhere  # never the CyBreath of another folder (the same name in Docker)
[ -f "$ENV_FILE" ] || fail "CyBreath is not installed here."
is_running || fail "CyBreath is not running: open it first."
backups_running || fail "The backups are not running: is their disk connected?
  $(env_get CYBREATH_BACKUPS)
Connect it, open CyBreath again, then try once more."

echo "Backing up (the first time every recording is encrypted: with many it takes some minutes)..."
if result="$(compose exec -T backup python manage.py backup 2>&1 </dev/null)"; then
    say "$result"
else
    fail "$result"
fi
