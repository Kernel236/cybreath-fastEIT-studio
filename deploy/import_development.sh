#!/bin/bash
# The data of development (run.sh: db.sqlite3 and media/) into this installation, once: a NEW installation, before its
# administrator is created (the accounts of development come with the data). Nothing of development is moved or
# deleted: its database is only read, its recordings are copied.
#   1. is the installation new? (manage.py import_development --check, in the installation)
#   2. the database of development as JSON (manage.py import_development --dump, with the Python of development),
#      written in the data folder of the installation, where its container reads it;
#   3. the recordings copied: media/recordings -> CYBREATH_DATA/files/media/recordings;
#   4. into the installation: every recording checked (there, and identical to the one uploaded), then loaddata, then
#      every object counted; the JSON deleted (it holds the data, and the hashes of the passwords);
#   5. a backup at once: from today the data of development are in the backups.
# To try it on a copy: CYBREATH_SQLITE=/somewhere/copy.sqlite3 and CYBREATH_MEDIA_ROOT=/somewhere/media.
set -euo pipefail
. "$(dirname "$0")/lib.sh"

need_docker
[ -f "$ENV_FILE" ] || fail "CyBreath is not installed here: install it first (New installation), without creating its administrator."
is_running || fail "CyBreath is not running: open it first (and do not create its administrator)."
python="$REPO/.venv/bin/python"
[ -x "$python" ] || fail "The Python of development is not here: $python"
media="${CYBREATH_MEDIA_ROOT:-$REPO/media}"
data="$(env_get CYBREATH_DATA)"
json="$data/files/import/development.json"
# The JSON never stays behind, not even when something fails.
trap 'status=$?; rm -f "$json"; (exit $status); on_exit' EXIT

# In the installation, without reading the answers of this terminal.
in_installation() {
    compose exec -T app python manage.py import_development "$@" </dev/null
}
# What a command of Django said when it refused (its CommandError), without the rest.
refusal() {
    printf '%s\n' "$1" | sed -n '/^CommandError: /,$p' | sed 's/^CommandError: //'
}

echo "1. Is this installation new?"
answer="$(in_installation - --check 2>&1)" || fail "$(refusal "$answer")"

echo "2. The database of development, as JSON..."
(umask 077 && mkdir -p "$data/files/import")
(cd "$REPO" && umask 077 && "$python" manage.py import_development --dump "$json")

echo "3. The recordings, copied (the originals stay in development)..."
if [ -d "$media/recordings" ]; then
    needed="$(du -sk "$media/recordings" | cut -f1)"
    free="$(df -Pk "$data" | awk 'NR == 2 { print $4 }')"
    [ "$needed" -lt "$free" ] || fail "Not enough space for the recordings in $data: $((needed / 1000000)) GB needed."
    mkdir -p "$data/files/media/recordings"
    cp -a "$media/recordings/." "$data/files/media/recordings/"
fi

echo "4. Into the installation: the recordings checked, the data loaded, every object counted..."
report="$(in_installation /data/import/development.json 2>&1)" || fail "$(refusal "$report")

The copied recordings stay in $data/files/media/recordings: the next attempt checks them again."
rm -f "$json"
echo "$report"

echo "5. A backup now (the first time every recording is encrypted: with many it takes some minutes)..."
if backups_running; then
    saved="$(compose exec -T backup python manage.py backup 2>&1 </dev/null)" || saved="The backup did not finish: $(refusal "$saved"). Try again with deploy/backup.sh."
else
    saved="The backups are not running (is their disk connected?): make one with deploy/backup.sh as soon as it is."
fi

say "$report

$saved

Log in with your account of development: the setup page is no longer needed."
