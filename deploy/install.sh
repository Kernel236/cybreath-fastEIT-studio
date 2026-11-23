#!/bin/bash
# Install CyBreath on this computer, once (the launcher calls it while there is no .env). Two ways:
#   new      the folder of the backups (a new, empty one) and where to keep the new key that opens them;
#   restore  (the choice at the start, or deploy/restore.sh) the folder of the backups of another installation, the
#            day, its key: the database and the recordings come back, checked; the backups go on in the same folder,
#            with the same key (one folder of backups, one key).
# For both: who opens it (this computer alone, or the network too); the images (Docker builds them here: some minutes
# the first time); the folders of the data, the secrets, the .env; then the first start (start.sh).
# Everything it decides is in the .env (see .env.example): to change a setting later, change the .env and restart.
set -euo pipefail
. "$(dirname "$0")/lib.sh"

[ ! -f "$ENV_FILE" ] || fail "CyBreath is already installed here: its settings are in $ENV_FILE."
need_docker
# One CyBreath at a time on a computer: the same ports, and the same name of its services in Docker (a second
# installation would talk to the database of the first).
running="$(running_folder)"
[ -z "$running" ] || fail "CyBreath is running on this computer, from:
  $running
Stop it there first, then install."
# Installed in another folder, even if stopped: an update is a git pull there, not a new folder. Only for a real
# installation (its .env in the folder of the app), not for one that only tries the scripts.
if [ "$ENV_FILE" = "$REPO/.env" ] && other="$(installed_elsewhere)"; then
    fail "CyBreath is already installed on this computer, in:
  $other
Open it from there (CyBreath, among the applications). To update it, see the guide: a git pull in that folder.
To move it here instead: a backup, stop it, move the .env and the data folder out of that folder, then open this
one again and choose 'Restore from backups'."
fi

data="${CYBREATH_DATA:-$REPO/data}"
[ ! -e "$data/files/.cybreath" ] || fail "There is already a data folder of CyBreath here, from an earlier installation:
  $data
To use it again, put back its .env. To start from zero, move that folder out of the folder of the app first."
cancelled="Installation cancelled: nothing was changed."

restoring=""
if [ "${1:-}" = --restore ]; then
    restoring=1
elif ! ask "Welcome to CyBreath - fastEIT Studio. This installs it on this computer.

Is it a new installation, or do you bring here the data of another one from its backups (a new computer, or a fresh start)?" "New installation" "Restore from backups"; then
    restoring=1
fi

if [ -n "$restoring" ]; then
    say "The data come back from the backups into:
  $data

You choose:
  1. who opens CyBreath: only this computer, or also the other computers of the network;
  2. the folder of the backups (for example on the external SSD);
  3. the day to restore (the last one, or an earlier one);
  4. the key that opens them (cybreath-backup-key.txt).
The backups then go on in the same folder, with the same key."
else
    say "The data (the database and the recordings) go in:
  $data

You choose three things:
  1. who opens CyBreath: only this computer, or also the other computers of the network;
  2. the folder of the backups, encrypted: better on another disk (an external SSD), a new folder made for them;
  3. where to keep the key that opens the backups."
fi

# A list, not a question with two buttons: closing it cancels the installation, never opens CyBreath to the network.
who="$(choose_one "Who opens CyBreath? (You can change it later: CYBREATH_LISTEN, in the .env.)" \
    "Only this computer: you work on it alone" "Also other computers: a demo, or colleagues on the network")" ||
    fail "$cancelled"
case "$who" in
    Also*) listen=0.0.0.0 && who="this computer and the others of the network" ;;
    *) listen=127.0.0.1 && who="only this computer" ;;  # anything unexpected: never the network
esac

if [ -n "$restoring" ]; then
    while true; do
        backups="$(choose_path folder "CyBreath - the folder of the backups to restore" "$HOME")" || fail "$cancelled"
        # The archives of the database, the last one first, as days: 2026-11-18 00:16:16.
        days="$(cd "$backups/database" 2>/dev/null && ls -1r cybreath-*.tar.age 2>/dev/null |
            sed 's/^cybreath-\(....-..-..\)-\(..\)\(..\)\(..\)\.tar\.age$/\1 \2:\3:\4/')" || days=""
        if [ ! -f "$backups/$BACKUPS_MARK" ]; then
            problem="This is not a folder of backups of CyBreath: it has no $BACKUPS_MARK."
        elif [ -z "$days" ]; then
            problem="This folder has no backup of the database: its database/ is empty."
        else
            break
        fi
        say "$problem Choose another folder."
    done

    old_ifs="$IFS"
    IFS='
'
    set -f
    # shellcheck disable=SC2086 # one day per line
    day="$(choose_one "CyBreath - the day to restore (the last one first)" $days)" || fail "$cancelled"
    set +f
    IFS="$old_ifs"
    archive="cybreath-$(printf '%s' "$day" | sed 's/^\(....-..-..\) \(..\):\(..\):\(..\)$/\1-\2\3\4/').tar.age"
    [ -f "$backups/database/$archive" ] || fail "There is no backup of $day in $backups."

    while true; do
        key="$(choose_path existing "CyBreath - the key of the backups (cybreath-backup-key.txt)" \
            "$HOME/cybreath-backup-key.txt")" || fail "$cancelled"
        if [ -f "$key" ] && grep -q '^AGE-SECRET-KEY-1' "$key"; then
            break
        fi
        say "This file is not a key of the backups (it has no line AGE-SECRET-KEY-1...). Choose cybreath-backup-key.txt."
    done
else
    while true; do
        backups="$(choose_path folder "CyBreath - the folder of the backups" "$HOME")" || fail "$cancelled"
        problem=""
        case "$backups/" in
            "$data/"*) problem="The backups inside the data folder would be lost with it." ;;
            "$REPO/"*) problem="The backups inside the folder of the app: an update could take them away." ;;
        esac
        if [ -f "$backups/$BACKUPS_MARK" ]; then
            # One folder, one key: the backups of another installation are never mixed with new ones.
            problem="This folder holds the backups of another installation of CyBreath: choose a new folder (or, to bring those data here, install again and choose Restore from backups)."
        elif [ -n "$(ls -A "$backups" 2>/dev/null)" ]; then
            problem="This folder is not empty: create a new folder for the backups (for example CyBreath backups)."
        fi
        [ -d "$backups" ] && [ -w "$backups" ] || problem="This folder does not exist or cannot be written: $backups"
        [ -n "$problem" ] || break
        say "$problem Choose another folder."
    done

    while true; do
        key="$(choose_path file "CyBreath - where to keep the key of the backups" "$HOME/cybreath-backup-key.txt")" ||
            fail "$cancelled"
        problem=""
        case "$key" in
            "$backups"/*) problem="The key next to the backups: whoever finds the disk would have both." ;;
            "$data"/*) problem="The key inside the data folder would be lost with it." ;;
            "$REPO"/*) problem="The key inside the folder of the app: it could end up in git, or in an image." ;;
        esac
        [ -d "$(dirname "$key")" ] || problem="This folder does not exist: $(dirname "$key")"
        [ ! -e "$key" ] || problem="$key already exists: it may be the key of older backups."
        [ -n "$problem" ] || break
        say "$problem Choose another place (for example your home folder)."
    done
fi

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
data_made=""
[ -e "$data" ] || data_made=1
(umask 077 && mkdir -p "$data/files" "$data/postgres" "$data/certs" "$data/ca")
touch "$data/files/.cybreath"

if [ -n "$restoring" ]; then
    # The command restore of the app, in a container with the backups and the key, both read-only.
    restore_command() {
        compose run --rm --no-deps -T -v "$backups:/backups:ro" -v "$key:/restore/key.txt:ro" "$@" </dev/null
    }
    errors="$(mktemp)"
    # Does the key open this backup? Its backup.json says what it holds.
    until summary="$(restore_command --entrypoint python app manage.py restore "$archive" \
        --key /restore/key.txt --summary 2>"$errors")"; do
        problem="$(sed -n '/^CommandError: /,$p' "$errors" | sed 's/^CommandError: //')"
        [ -n "$problem" ] || { cat "$errors" >&2 && fail "The backup could not be read: the messages are above."; }
        say "$problem"
        key="$(choose_path existing "CyBreath - the key of the backups (cybreath-backup-key.txt)" "$key")" ||
            fail "$cancelled"
    done
    if ! ask "Restore this backup?

$summary

It becomes the database and the recordings of this installation." "Restore" "Cancel"; then
        [ -z "$data_made" ] || rm -rf "$data"
        rm -f "$ENV_FILE" "$errors"
        fail "$cancelled"
    fi
    # The same padlock as the backups: the new ones go on in the same folder, opened by the same key.
    recipient="$(docker run --rm --user "$(id -u):$(id -g)" -v "$key:/key.txt:ro" --entrypoint age-keygen "$IMAGE" \
        -y /key.txt)"
    env_set CYBREATH_BACKUP_RECIPIENT "$recipient"

    echo "Restoring the database and the recordings (with many recordings, some minutes)..."
    compose up -d --wait db
    if ! report="$(restore_command app python manage.py restore "$archive" --key /restore/key.txt 2>"$errors")"; then
        cat "$errors" >&2
        compose down
        fail "The restore did not finish:
$(sed -n '/^CommandError: /,$p' "$errors" | sed 's/^CommandError: //')

The backups are untouched. To try again: move the folder $data out of the folder of the app, open CyBreath again
and, if a recording was missing from the backups, choose an earlier day."
    fi
    rm -f "$errors"
else
    touch "$backups/$BACKUPS_MARK"  # its disk is connected; the first backup writes in it its padlock (a fingerprint)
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
fi

mv "$ENV_FILE" "$final_env"
ENV_FILE="$final_env"

[ "$ENV_FILE" != "$REPO/.env" ] || add_to_applications  # not for an installation only to try the scripts

if [ -n "$restoring" ]; then
    say "CyBreath is installed, with the data of the backup.

$report

  Who opens it: $who
  The data: $data
  The backups go on in: $backups (with the same key)

The settings are in $ENV_FILE. Next time, open CyBreath among your applications (or 'Install or open CyBreath', in the folder of the app). Now it starts: log in with the account you had."
else
    say "CyBreath is installed.

  Who opens it: $who
  The data: $data
  The backups: $backups
  The key of the backups: $key

Keep a copy of the key elsewhere (a USB stick, a password manager): without it the backups cannot be opened.

The settings are in $ENV_FILE. Next time, open CyBreath among your applications (or 'Install or open CyBreath', in the folder of the app). Now it starts."
fi

exec "$REPO/deploy/start.sh"
