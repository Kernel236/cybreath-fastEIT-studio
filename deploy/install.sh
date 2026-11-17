#!/bin/bash
# Install CyBreath on this computer, once (the launcher calls it while there is no .env):
#   1. three questions: who opens it (this computer alone, or the network too), the folder of the backups, where to
#      keep the key that opens them;
#   2. the images of the app and of nginx (Docker builds them here: some minutes the first time);
#   3. the folders of the data, the secrets, the key of the backups, the .env;
#   4. the first start (start.sh).
# Everything it decides is in the .env (see .env.example): to change a setting later, change the .env and restart.
set -euo pipefail
. "$(dirname "$0")/lib.sh"

[ ! -f "$ENV_FILE" ] || fail "CyBreath is already installed here: its settings are in $ENV_FILE."
need_docker

data="${CYBREATH_DATA:-$REPO/data}"
[ ! -e "$data/files/.cybreath" ] || fail "There is already a data folder of CyBreath here, from an earlier installation:
  $data
To use it again, put back its .env. To start from zero, move that folder somewhere else first."

say "Welcome to CyBreath - fastEIT Studio. This installs it on this computer.

The data (the database and the recordings) go in:
  $data

You choose three things:
  1. who opens it: only this computer, or also the other computers of the network;
  2. the folder of the backups, one a day, encrypted: better on another disk (an external SSD);
  3. where to keep the key that opens the backups."

if ask "Who opens CyBreath?

  Only this computer: you work on it alone (https://localhost/).
  Also other computers: a demo, or a server for colleagues on the same network.

You can change it later: CYBREATH_LISTEN, in the .env." "Only this computer" "Also other computers"; then
    listen=127.0.0.1
    who="only this computer"
else
    listen=0.0.0.0
    who="this computer and the others of the network"
fi

while true; do
    backups="$(choose_path folder "CyBreath - the folder of the backups" "$HOME")" ||
        fail "Installation cancelled: nothing was changed."
    problem=""
    case "$backups/" in "$data/"*) problem="The backups inside the data folder would be lost with it." ;; esac
    # An empty folder made for them (or one with backups of CyBreath already): the backups add folders of their own.
    [ -z "$(ls -A "$backups" 2>/dev/null)" ] || [ -f "$backups/$BACKUPS_MARK" ] ||
        problem="This folder is not empty: create a new folder for the backups (for example CyBreath backups)."
    [ -d "$backups" ] && [ -w "$backups" ] || problem="This folder does not exist or cannot be written: $backups"
    [ -n "$problem" ] || break
    say "$problem Choose another folder."
done

while true; do
    key="$(choose_path file "CyBreath - where to keep the key of the backups" "$HOME/cybreath-backup-key.txt")" ||
        fail "Installation cancelled: nothing was changed."
    problem=""
    case "$key" in
        "$backups"/*) problem="The key next to the backups: whoever finds the disk would have both." ;;
        "$data"/*) problem="The key inside the data folder would be lost with it." ;;
    esac
    [ -d "$(dirname "$key")" ] || problem="This folder does not exist: $(dirname "$key")"
    [ ! -e "$key" ] || problem="$key already exists: it may be the key of older backups."
    [ -n "$problem" ] || break
    say "$problem Choose another place (for example your home folder)."
done

# The settings go in a .env.tmp: it becomes the .env only at the end, so a broken installation can start again.
final_env="$ENV_FILE"
ENV_FILE="$final_env.tmp"
(umask 077 && cp "$REPO/.env.example" "$ENV_FILE")
random() { LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom 2>/dev/null | head -c "$1" || true; }
env_set CYBREATH_SECRET_KEY "$(random 60)"
env_set POSTGRES_PASSWORD "$(random 40)"
env_set CYBREATH_LISTEN "$listen"
env_set CYBREATH_HOSTS "localhost,127.0.0.1"  # start.sh writes the addresses of the moment
env_set CYBREATH_DATA "$data"
env_set CYBREATH_BACKUPS "$backups"
env_set CYBREATH_UID "$(id -u)"
env_set CYBREATH_GID "$(id -g)"

echo
echo "Building the images of CyBreath (some minutes the first time)..."
compose build

# Only this user opens the data folder: it will hold the recordings of patients.
(umask 077 && mkdir -p "$data/files" "$data/postgres" "$data/certs" "$data/ca")
touch "$data/files/.cybreath"
touch "$backups/$BACKUPS_MARK"  # without it the backups think their disk is not connected

echo "Making the key of the backups..."
secret="$(docker run --rm --entrypoint age-keygen "$IMAGE" 2>/dev/null)"
recipient="$(printf '%s\n' "$secret" | sed -n 's/^# public key: //p')"
[ -n "$recipient" ] || fail "The key of the backups could not be made."
(
    umask 077
    {
        echo "# CyBreath - fastEIT Studio: the key that opens the backups (made on $(date +%Y-%m-%d) for $REPO)."
        echo "# Keep a copy elsewhere (a USB stick, a password manager): without it the backups cannot be opened."
        printf '%s\n' "$secret"
    } >"$key"
)
env_set CYBREATH_BACKUP_RECIPIENT "$recipient"  # the padlock: it closes the backups, it cannot open them

mv "$ENV_FILE" "$final_env"
ENV_FILE="$final_env"

[ "$ENV_FILE" != "$REPO/.env" ] || add_to_applications  # not for an installation only to try the scripts

say "CyBreath is installed.

  Who opens it: $who
  The data: $data
  The backups: $backups
  The key of the backups: $key

Keep a copy of the key elsewhere (a USB stick, a password manager): without it the backups cannot be opened.

The settings are in $ENV_FILE. Next time, open CyBreath among your applications (or CyBreath.command, in the folder of the app). Now it starts."

exec "$REPO/deploy/start.sh"
