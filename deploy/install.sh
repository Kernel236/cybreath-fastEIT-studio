#!/bin/bash
# Install CyBreath on this computer, once (the launcher calls it while there is no .env). Two ways:
#   new      where the backups go (CyBreath makes its folder on the disk chosen); the new key that opens them goes in
#            the home folder;
#   restore  (the choice at the start, or deploy/restore.sh) the folder of the backups of another installation (or its
#            disk), the last day or an earlier one, its key (found by itself in the home folder): the database and the
#            recordings come back, checked; the backups go on in the same folder, with the same key.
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
To move it here instead: a backup, stop it, move the .env and the data folder out of that folder, then open this one again and choose 'Restore from backups'."
fi

data="${CYBREATH_DATA:-$REPO/data}"
[ ! -e "$data/files/.cybreath" ] || fail "There is already a data folder of CyBreath here, from an earlier installation:
  $data
To use it again, put back its .env. To start from zero, move that folder out of the folder of the app first."
cancelled="Installation cancelled: nothing was changed."

restoring=""
if [ "${1:-}" = --restore ]; then
    restoring=1
elif ! ask "Welcome to CyBreath - fastEIT Studio.

Is this a new installation, or are you bringing back the data of another one from its backups?" \
    "New installation" "Restore from backups"; then
    restoring=1
fi

# A list, not a question with two buttons: closing it cancels the installation, never opens CyBreath to the network.
who="$(choose_one "Who will open CyBreath?" \
    "Only this computer: you work on it alone" "Also other computers on this network: a demo, or colleagues")" ||
    fail "$cancelled"
case "$who" in
    Also*) listen=0.0.0.0 ;;
    *) listen=127.0.0.1 ;;  # anything unexpected: never the network
esac

if [ -n "$restoring" ]; then
    ask "Where are the backups?

Choose their folder, or the disk that holds it." "Choose the folder" "Cancel" || fail "$cancelled"
    while true; do
        chosen="$(choose_path folder "Choose the folder of the backups, or its disk" "$HOME")" || fail "$cancelled"
        # The folder itself, or the first one inside it with the mark of the backups (the disk chosen, not the folder).
        backups="$chosen"
        for folder in "$chosen"/*/; do
            [ -f "$backups/$BACKUPS_MARK" ] || [ ! -f "$folder$BACKUPS_MARK" ] || backups="${folder%/}"
        done
        # The archives of the database, the last one first, as days: 2026-11-18 00:16:16.
        days="$(cd "$backups/database" 2>/dev/null && ls -1r cybreath-*.tar.age 2>/dev/null |
            sed 's/^cybreath-\(....-..-..\)-\(..\)\(..\)\(..\)\.tar\.age$/\1 \2:\3:\4/')" || days=""
        if [ ! -f "$backups/$BACKUPS_MARK" ]; then
            problem="There are no backups of CyBreath here."
        elif [ -z "$days" ]; then
            problem="This folder of backups has no backup of the database yet."
        elif [[ "$backups" == *"'"* ]]; then
            problem="CyBreath cannot use a folder with a quote (') in its path: rename the disk or the folder, or copy the backups to another place."
        else
            break
        fi
        say "$problem Choose another folder."
    done

    day="$(printf '%s\n' "$days" | head -n 1)"
    if ! ask "Restore the last backup, made on $day?

From: $backups" "Restore it" "Choose an earlier day"; then
        old_ifs="$IFS"
        IFS='
'
        set -f
        # shellcheck disable=SC2086 # one day per line
        day="$(choose_one "Which backup? (the last one first)" $days)" || fail "$cancelled"
        set +f
        IFS="$old_ifs"
    fi
    archive="cybreath-$(printf '%s' "$day" | sed 's/^\(....-..-..\) \(..\):\(..\):\(..\)$/\1-\2\3\4/').tar.age"
    [ -f "$backups/database/$archive" ] || fail "There is no backup of $day in $backups."

    key="$HOME/cybreath-backup-key.txt"  # a copy already in the home folder: no window
    until [ -f "$key" ] && grep -q '^AGE-SECRET-KEY-1' "$key"; do
        [ ! -f "$key" ] || say "This file is not the key of the backups. Choose cybreath-backup-key.txt."
        key="$(choose_path existing "Choose the key of the backups (cybreath-backup-key.txt)" \
            "$HOME/cybreath-backup-key.txt")" || fail "$cancelled"
    done
else
    ask "Where should the backups go?

Choose a disk, better an external one: CyBreath makes its folder \"CyBreath backups\" there and saves an encrypted backup every day." "Choose the disk" "Cancel" || fail "$cancelled"
    while true; do
        chosen="$(choose_path folder "Choose the disk or the folder for the backups" "$HOME")" || fail "$cancelled"
        backups="$chosen"
        [ -z "$(ls -A "$chosen" 2>/dev/null)" ] || backups="$chosen/CyBreath backups"  # an empty folder as it is
        problem=""
        case "$backups/" in
            "$data/"*) problem="Here the backups would be inside the data folder, and lost with it. Choose another place." ;;
            "$REPO/"*) problem="Here the backups would be inside the folder of the app, and an update could remove them. Choose another place." ;;
        esac
        if [ -f "$chosen/$BACKUPS_MARK" ] || [ -f "$backups/$BACKUPS_MARK" ]; then
            # One folder, one key: the backups of another installation are never mixed with new ones.
            problem="Here are the backups of another installation of CyBreath. Choose another place.

To bring their data here instead, cancel, then install again and choose Restore from backups."
        elif [ -n "$(ls -A "$backups" 2>/dev/null)" ]; then
            problem="There is already a folder \"CyBreath backups\" here, with files in it. Choose another place."
        fi
        [ -d "$chosen" ] && [ -w "$chosen" ] || problem="CyBreath cannot write in $chosen. Choose another place."
        [[ "$backups" != *"'"* ]] ||
            problem="CyBreath cannot use a place with a quote (') in its path: rename the disk or the folder, or choose another place."
        if [ -z "$problem" ]; then
            # The window opens on the home folder: OK there puts the backups on the disk of the data.
            same_disk "$chosen" "$data" || break
            ask "These backups would be on the same disk as the data of CyBreath: they help after a mistake, not when the disk breaks. Another disk is safer, for example an external one." \
                "Keep this place" "Choose another place" && break
            continue
        fi
        say "$problem"
    done
    key="$HOME/cybreath-backup-key.txt"  # on this computer, never on the disk of the backups
    [ ! -e "$key" ] || key="$HOME/cybreath-backup-key-$(date +%Y-%m-%d-%H%M%S).txt"  # never over an older key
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

notify "Preparing CyBreath: the first time it takes a few minutes. A window will say when it is ready."
compose build

# Only this user opens the data folder: it will hold the recordings of patients.
data_made=""
[ -e "$data" ] || data_made=1
# A restore that stops before the database: nothing of this installation stays, the next try starts clean.
undo() {
    if [ -n "$data_made" ]; then rm -rf "$data"; else rm -f "$data/files/.cybreath"; fi
    rm -f "$ENV_FILE" "${errors:-}"
}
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
        [ -n "$problem" ] || { cat "$errors" >&2 && undo && fail "The backup could not be read: the messages are above."; }
        case "$problem" in
            "This key does not open"*) ;;  # another key may: ask for it
            *)
                undo  # a damaged backup: no key opens it
                fail "$problem

Nothing was changed. To restore an earlier day: open CyBreath again, choose Restore from backups, then Choose an earlier day."
                ;;
        esac
        say "$problem"
        key="$(choose_path existing "CyBreath - the key of the backups (cybreath-backup-key.txt)" "$key")" ||
            { undo && fail "$cancelled"; }
    done
    if ! ask "Restore this backup?

$summary

It becomes the database and the recordings of this installation." "Restore" "Cancel"; then
        undo
        fail "$cancelled"
    fi
    # The same padlock as the backups: the new ones go on in the same folder, opened by the same key.
    recipient="$(docker run --rm --user "$(id -u):$(id -g)" -v "$key:/key.txt:ro" --entrypoint age-keygen "$IMAGE" \
        -y /key.txt)"
    env_set CYBREATH_BACKUP_RECIPIENT "$recipient"

    notify "Restoring the database and the recordings. With many recordings this takes a few minutes."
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
    (umask 077 && mkdir -p "$backups")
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

New backups go to $backups, with the same key.

Log in with the account you had. Next time, open CyBreath from your applications."
else
    say "CyBreath is installed.

The backups: $backups
Their key: $key

Copy the key to a USB stick or a password manager: without it the backups cannot be opened.

Next time, open CyBreath from your applications."
fi

exec "$REPO/deploy/start.sh"
