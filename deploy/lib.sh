# The pieces shared by the scripts of an installation (cybreath.sh, install.sh, start.sh, stop.sh): the windows that
# talk to the person, the .env, Docker, the address of this computer. Written for the bash of the Mac too (3.2).
#
# To try the scripts without touching the real installation (only for tests):
#   CYBREATH_ENV=/somewhere/.env   another .env (and with it other data and backups)
#   CYBREATH_DATA=/somewhere/data  the data folder of a new installation (install.sh; then it is in the .env)
#   CYBREATH_UI=text               the questions in the terminal, no windows

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
ENV_FILE="${CYBREATH_ENV:-$REPO/.env}"
IMAGE=cybreath-app:local

# --- The windows -------------------------------------------------------------------------------------------------

# mac (AppleScript), kde (kdialog), zenity (GNOME and the others), text (the terminal: no screen, or CYBREATH_UI).
pick_ui() {
    if [ -n "${CYBREATH_UI:-}" ]; then
        echo "$CYBREATH_UI"
    elif [ "$(uname -s)" = Darwin ]; then
        echo mac
    elif [ -z "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then
        echo text
    elif command -v kdialog >/dev/null && [[ "${XDG_CURRENT_DESKTOP:-}" == *KDE* ]]; then
        echo kde
    elif command -v zenity >/dev/null; then
        echo zenity
    elif command -v kdialog >/dev/null; then
        echo kde
    else
        echo text
    fi
}
UI="$(pick_ui)"

# AppleScript with the texts passed as arguments, never pasted into the script: a quote in a path cannot break it.
apple() {
    local script="$1"
    shift
    osascript -e 'on run argv' -e 'activate' -e "$script" -e 'end run' "$@"
}

# A message, with OK. Also written in the terminal, for the record.
say() {
    echo "$1"
    case "$UI" in
        mac) apple 'display dialog (item 1 of argv) buttons {"OK"} default button 1 with title "CyBreath"' "$1" \
            >/dev/null || true ;;
        kde) kdialog --title CyBreath --msgbox "$1" 2>/dev/null || true ;;
        zenity) zenity --info --title CyBreath --no-markup --text "$1" 2>/dev/null || true ;;
    esac
}

# A notice that asks for nothing (a notification of the system, while a long step runs). Also in the terminal.
notify() {
    echo "$1"
    case "$UI" in
        mac) apple 'display notification (item 1 of argv) with title "CyBreath"' "$1" >/dev/null 2>&1 || true ;;
        kde | zenity) notify-send --app-name CyBreath CyBreath "$1" 2>/dev/null || true ;;
    esac
}

# An error: the message (in the terminal and in a window), then the end of the script.
fail() {
    FAILED=1
    echo "CyBreath: $1" >&2
    error_window "$1"
    exit 1
}

error_window() {
    case "$UI" in
        mac) apple 'display dialog (item 1 of argv) buttons {"OK"} default button 1 with title "CyBreath" with icon stop' \
            "$1" >/dev/null || true ;;
        kde) kdialog --title CyBreath --error "$1" 2>/dev/null || true ;;
        zenity) zenity --error --title CyBreath --no-markup --text "$1" 2>/dev/null || true ;;
    esac
}

# A question with two answers: true for the first one. Closing the window answers the second one.
ask() {
    local answer
    case "$UI" in
        mac) [ "$(apple 'button returned of (display dialog (item 1 of argv) buttons {item 3 of argv, item 2 of argv} default button 2 with title "CyBreath")' "$1" "$2" "$3")" = "$2" ] ;;
        kde) kdialog --title CyBreath --yes-label "$2" --no-label "$3" --yesno "$1" 2>/dev/null ;;
        zenity) zenity --question --title CyBreath --no-markup --ok-label "$2" --cancel-label "$3" --text "$1" \
            2>/dev/null ;;
        *)
            printf '\n%s\n  1) %s\n  2) %s\nType 1 or 2 (Enter: 1): ' "$1" "$2" "$3"
            read -r answer || return 1  # the input ended: as closing the window (the second)
            [ "${answer:-1}" = 1 ]  # Enter: the first, as the default button of the windows
            ;;
    esac
}

# A folder (folder) or a file that exists (existing): its path; false when the window is closed.
choose_path() {
    local kind="$1" title="$2" default="$3" answer
    case "$UI:$kind" in
        mac:folder) answer="$(apple 'POSIX path of (choose folder with prompt (item 1 of argv) default location (POSIX file (item 2 of argv)))' "$title" "$default")" ;;
        mac:existing) answer="$(apple 'POSIX path of (choose file with prompt (item 1 of argv) default location (POSIX file (item 2 of argv)))' "$title" "$(dirname "$default")")" ;;
        kde:folder) answer="$(kdialog --title "$title" --getexistingdirectory "$default" 2>/dev/null)" ;;
        kde:existing) answer="$(kdialog --title "$title" --getopenfilename "$default" 2>/dev/null)" ;;
        zenity:folder) answer="$(zenity --file-selection --directory --title "$title" --filename "$default/" 2>/dev/null)" ;;
        zenity:existing) answer="$(zenity --file-selection --title "$title" --filename "$default" 2>/dev/null)" ;;
        *)
            printf '\n%s\nPress Enter for %s, or type another path: ' "$title" "$default" >&2
            read -r answer || return 1  # the input ended: as closing the window, never the default again and again
            answer="${answer:-$default}"
            ;;
    esac || return 1
    case "$answer" in
        "~") answer="$HOME" ;;
        "~/"*) answer="$HOME/${answer#"~/"}" ;;
        /*) ;;
        ?*) answer="$PWD/$answer" ;;  # typed in the terminal from here: the .env needs the whole path
    esac
    [ "$answer" = / ] || answer="${answer%/}"
    [ -n "$answer" ] && printf '%s\n' "$answer"
}

# One of a list (the first is the default): the one chosen; false when the window is closed.
choose_one() {
    local title="$1" answer i
    shift
    case "$UI" in
        mac)
            answer="$(apple 'choose from list (items 2 thru -1 of argv) with prompt (item 1 of argv) default items {item 2 of argv}' "$title" "$@")" || return 1
            [ "$answer" != false ] || return 1
            ;;
        kde) answer="$(kdialog --title CyBreath --combobox "$title" "$@" --default "$1" 2>/dev/null)" || return 1 ;;
        zenity)
            # A list with the first row already chosen: OK without touching it takes the first, as the other windows.
            local rows=() first=TRUE item
            for item in "$@"; do
                rows+=("$first" "$item")
                first=FALSE
            done
            answer="$(zenity --list --radiolist --hide-header --title CyBreath --text "$title" --column "" \
                --column "" --print-column=2 --height 420 "${rows[@]}" 2>/dev/null)" || return 1
            ;;
        *)
            printf '\n%s\n' "$title" >&2
            i=0
            for answer in "$@"; do
                i=$((i + 1))
                printf '  %d) %s\n' "$i" "$answer" >&2
            done
            printf 'Type a number (Enter: 1): ' >&2
            read -r i || return 1  # the input ended: as closing the window
            i="${i:-1}"
            case "$i" in "" | *[!0-9]* | 0) return 1 ;; esac
            [ "$i" -le "$#" ] || return 1
            eval "answer=\${$i}"  # i is a number from 1 to the number of items
            ;;
    esac
    [ -n "$answer" ] && printf '%s\n' "$answer"
}

open_browser() {
    case "$UI" in
        text) ;;
        mac) open "$1" ;;
        *) setsid xdg-open "$1" >/dev/null 2>&1 & ;;  # setsid: the browser stays open when the terminal closes
    esac
}

# A failure nobody foresaw (a command of Docker, a full disk): a window says so, and the terminal of the launcher
# stays open with the messages until Enter.
on_exit() {
    local status=$?
    [ "$status" != 0 ] || return 0
    if [ -z "${FAILED:-}" ]; then
        echo "CyBreath: something went wrong; the messages above say what." >&2
        error_window "Something went wrong. The messages are in the terminal window: keep it open."
    fi
    if [ "$UI" != text ] && [ -t 0 ]; then
        read -r -p "Press Enter to close this window. " _ || true
    fi
}
trap on_exit EXIT

# CyBreath among the applications of this computer, with its icon; both open the launcher in a terminal.
#   Linux: an entry of the menu (~/.local/share/applications/cybreath.desktop).
#   Mac: a small app (~/Applications/CyBreath.app, it can go in the Dock) that opens the launcher in the Terminal.
# The icon of the Mac (deploy/CyBreath.icns) is logo.svg on a white tile, at the sizes Finder and the Dock use.
add_to_applications() {
    local app="$HOME/Applications/CyBreath.app/Contents"
    case "$(uname -s)" in
        Linux)
            mkdir -p "$HOME/.local/share/applications"
            cat >"$HOME/.local/share/applications/cybreath.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=CyBreath
Comment=Start or stop CyBreath - fastEIT Studio
Exec="$REPO/deploy/cybreath.sh"
Icon=$REPO/cybreath/static/cybreath/logo.svg
Terminal=true
Categories=Science;
EOF
            # The menu learns the new entry at once: KDE keeps a cache of the menu, which kept starting the folder
            # of before (2026-11-20). Each tool only if this desktop has it.
            if command -v kbuildsycoca6 >/dev/null 2>&1; then
                kbuildsycoca6 >/dev/null 2>&1 || true
            elif command -v kbuildsycoca5 >/dev/null 2>&1; then
                kbuildsycoca5 >/dev/null 2>&1 || true
            fi
            if command -v update-desktop-database >/dev/null 2>&1; then
                update-desktop-database "$HOME/.local/share/applications" >/dev/null 2>&1 || true
            fi
            ;;
        Darwin)
            mkdir -p "$app/MacOS" "$app/Resources"
            cp "$REPO/deploy/CyBreath.icns" "$app/Resources/CyBreath.icns"
            printf '#!/bin/bash\nexec open -a Terminal %q\n' "$REPO/CyBreath.command" >"$app/MacOS/CyBreath"
            chmod +x "$app/MacOS/CyBreath"
            cat >"$app/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key><string>CyBreath</string>
    <key>CFBundleIdentifier</key><string>local.cybreath.launcher</string>
    <key>CFBundleExecutable</key><string>CyBreath</string>
    <key>CFBundleIconFile</key><string>CyBreath</string>
    <key>CFBundlePackageType</key><string>APPL</string>
    <key>CFBundleVersion</key><string>1</string>
</dict>
</plist>
EOF
            ;;
    esac
}

# --- The .env ----------------------------------------------------------------------------------------------------

# The value of a setting, without the quotes around it (single, as env_set writes them, or double, by hand).
env_get() {
    local value=""
    [ -f "$ENV_FILE" ] && value="$(sed -n "s/^$1=//p" "$ENV_FILE" | tail -n 1)"
    case "$value" in \'*\') value="${value#\'}" && value="${value%\'}" ;; esac
    case "$value" in \"*\") value="${value#\"}" && value="${value%\"}" ;; esac
    printf '%s' "$value"
}

# Write a setting in place of its line (or at the end), between quotes when it has spaces. Only this user reads it.
env_set() {
    local value="$2"
    case "$value" in *"'"* | *"
"*) fail "A setting cannot contain a quote or a new line: $value" ;; esac
    case "$value" in *[!A-Za-z0-9_./,:@+-]*) value="'$value'" ;; esac
    (
        umask 077
        NAME="$1" VALUE="$value" awk '
            index($0, ENVIRON["NAME"] "=") == 1 { print ENVIRON["NAME"] "=" ENVIRON["VALUE"]; found = 1; next }
            { print }
            END { if (!found) print ENVIRON["NAME"] "=" ENVIRON["VALUE"] }
        ' "$ENV_FILE" >"$ENV_FILE.new"
    )
    mv "$ENV_FILE.new" "$ENV_FILE"
}

# --- The disks ---------------------------------------------------------------------------------------------------

# The disk of a path (its file system, as df names it), or of its nearest folder that exists.
disk_of() {
    local path="$1"
    while [ ! -e "$path" ]; do path="$(dirname "$path")"; done
    df -P "$path" 2>/dev/null | awk 'NR == 2 { print $1 }'
}

# True when two paths are on the same disk.
same_disk() {
    local first second
    first="$(disk_of "$1")"
    second="$(disk_of "$2")"
    [ -n "$first" ] && [ "$first" = "$second" ]
}

# --- Docker ------------------------------------------------------------------------------------------------------

need_docker() {
    local problem
    command -v docker >/dev/null ||
        fail "Docker is not installed on this computer. Install it (Docker Desktop on a Mac), then open CyBreath again."
    problem="$(docker info 2>&1 >/dev/null)" || case "$problem" in
        *"permission denied"*)
            # Linux, just after Docker was installed: this user is not yet in the group that may use it.
            fail "This user may not use Docker yet. In a terminal, once: sudo usermod -aG docker $USER
Then log out and in again (or restart), and open CyBreath again." ;;
        *) fail "Docker is not running. Start it (Docker Desktop on a Mac; on Linux: sudo systemctl start docker), then open CyBreath again." ;;
    esac
    docker compose version >/dev/null 2>&1 ||
        fail "Docker Compose is missing: install the Docker Compose plugin, then open CyBreath again."
}

# --- One CyBreath per computer -----------------------------------------------------------------------------------
# Its containers have one name (cybreath-*, the name in docker-compose.yml): a start from a second folder would take
# the place of the first without a word (it happened on 2026-11-20, from a menu that still knew the old folder).

# The folder the running CyBreath was started from, if one runs (Docker keeps it as a label of its containers).
running_folder() {
    docker ps --filter "label=com.docker.compose.project=${COMPOSE_PROJECT_NAME:-cybreath}" \
        --format '{{.Label "com.docker.compose.project.working_dir"}}' 2>/dev/null | head -n 1
}

# Stop here when CyBreath runs from another folder.
refuse_if_elsewhere() {
    local folder
    folder="$(running_folder)"
    [ -z "$folder" ] || [ "$folder" = "$REPO" ] || fail "CyBreath is already running on this computer, from another folder:
  $folder
Open or stop it from there (CyBreath, among the applications)."
}

# The folder the entry of the applications opens (Linux: the .desktop; Mac: CyBreath.app), when it is another folder
# still installed (with its .env): that entry is already the mark of where CyBreath lives on this computer.
installed_elsewhere() {
    local folder=""
    case "$(uname -s)" in
        Linux)
            folder="$(sed -n 's|^Exec="\(.*\)/deploy/cybreath\.sh"$|\1|p' \
                "$HOME/.local/share/applications/cybreath.desktop" 2>/dev/null)"
            ;;
        Darwin)
            # The line written by add_to_applications: exec open -a Terminal <the launcher, quoted with %q>.
            folder="$(sed -n 's|^exec open -a Terminal ||p' "$HOME/Applications/CyBreath.app/Contents/MacOS/CyBreath" \
                2>/dev/null | sed 's|\\\(.\)|\1|g')"
            folder="${folder%/CyBreath.command}"
            ;;
    esac
    [ -n "$folder" ] && [ "$folder" != "$REPO" ] && [ -f "$folder/.env" ] && printf '%s\n' "$folder"
}

# docker compose for this installation, from any folder.
# Without the icons of its progress (an older Compose ignores the variable): the scripts say each step themselves, and
# errors are printed all the same.
compose() {
    COMPOSE_PROGRESS=quiet docker compose --project-directory "$REPO" -f "$REPO/docker-compose.yml" --env-file "$ENV_FILE" "$@"
}

is_running() {
    [ -n "$(compose ps --status running --quiet app 2>/dev/null)" ]
}

# --- The backups (cybreath/backup.py) ----------------------------------------------------------------------------

BACKUPS_MARK=.cybreath-backups  # in the folder of the backups: its disk is connected

# The folder of the backups is there, with its mark (an external disk not connected: no).
backups_ready() {
    [ -f "$(env_get CYBREATH_BACKUPS)/$BACKUPS_MARK" ]
}

backups_running() {
    [ -n "$(compose ps --status running --quiet backup 2>/dev/null)" ]
}

# --- The address of this computer --------------------------------------------------------------------------------

# Its IP in the network of the moment; nothing without a network.
local_ip() {
    local iface=""
    if [ "$(uname -s)" = Darwin ]; then
        iface="$(route -n get default 2>/dev/null | awk '/interface:/ { print $2 }')" || true
        [ -z "$iface" ] || ipconfig getifaddr "$iface" 2>/dev/null || true
    else
        { ip route get 1.1.1.1 2>/dev/null || true; } | sed -n 's/.* src \([0-9.]*\).*/\1/p'
    fi
}

# Its name, as the other computers may call it (name and name.local); nothing when it is not a plain name.
local_name() {
    local name
    if [ "$(uname -s)" = Darwin ]; then
        name="$(scutil --get LocalHostName 2>/dev/null)" || name=""
    else
        name="$(uname -n)"
        name="${name%%.*}"
    fi
    name="$(printf '%s' "$name" | tr '[:upper:]' '[:lower:]')"
    case "$name" in "" | localhost | *[!a-z0-9-]*) ;; *) printf '%s' "$name" ;; esac
}

# True when the other computers of the network open CyBreath too (CYBREATH_LISTEN is not 127.0.0.1).
shared() {
    case "$(env_get CYBREATH_LISTEN)" in "" | 127.0.0.1) return 1 ;; esac
}

# The addresses CyBreath answers to (CYBREATH_HOSTS): this computer itself; when shared, first the IP of the moment
# and the name of this computer.
current_hosts() {
    local ip name hosts=""
    if shared; then
        ip="$(local_ip)"
        name="$(local_name)"
        [ -z "$ip" ] || hosts="$ip,"
        [ -z "$name" ] || hosts="$hosts$name,$name.local,"
    fi
    printf '%s' "${hosts}localhost,127.0.0.1"
}

# Where the other computers open CyBreath: its IP of the moment, or its name (name.local, which this computer announces
# on the network: Bonjour on the Mac, Avahi on Linux). Nothing when only this computer opens it, or without a network.
links_for_others() {
    local ip name
    shared || return 0
    ip="$(local_ip)"
    [ -n "$ip" ] || return 0
    name="$(local_name)"
    printf 'https://%s/' "$ip"
    [ -z "$name" ] || printf ' or https://%s.local/' "$name"
}

# The certificate of nginx for these addresses (CYBREATH_DATA/certs), signed by the authority of this installation:
# mkcert makes it in CYBREATH_DATA/ca the first time, then always uses the same one, so a browser that trusts it keeps
# trusting it when the IP changes. nginx never sees the authority, only the certificate.
make_certificate() {
    local data="$1" hosts="$2" list out
    IFS=, read -r -a list <<<"$hosts"
    mkdir -p "$data/ca" "$data/certs"
    # What mkcert says (with its emoji) only if it fails.
    out="$(docker run --rm --user "$(id -u):$(id -g)" -e CAROOT=/ca -v "$data/ca:/ca" -v "$data/certs:/certs" \
        --entrypoint mkcert "$IMAGE" -cert-file /certs/cert.pem -key-file /certs/key.pem "${list[@]}" 2>&1)" ||
        { printf '%s\n' "$out" >&2; return 1; }
}

# nginx and gunicorn answer: asked from inside the container of the app, which has Python (the computer may have no
# curl). Any answer below 500 is an answer; a 502 is nginx up, gunicorn not yet.
answers() {
    compose exec -T app python -c '
import ssl, sys, urllib.error, urllib.request
request = urllib.request.Request("https://nginx/", headers={"Host": "localhost"})
try:
    urllib.request.urlopen(request, context=ssl._create_unverified_context(), timeout=5)
except urllib.error.HTTPError as error:
    sys.exit(error.code >= 500)
' </dev/null >/dev/null 2>&1
}

# Until it answers: the first start creates the database, up to a minute or two.
wait_until_up() {
    local i
    for i in $(seq 1 90); do
        if answers; then
            return 0
        fi
        sleep 2
    done
    return 1
}

# The setup code while the administrator is not created yet (its file exists until then); nothing afterwards.
pending_setup_code() {
    [ ! -f "$(env_get CYBREATH_DATA)/files/media/.setup_code" ] || setup_code
}

# The setup code of a new installation, the last one printed in the log of the web server.
setup_code() {
    compose logs --no-log-prefix app 2>/dev/null |
        sed -n 's/^ *\([A-Z0-9]\{4\}-[A-Z0-9]\{4\}-[A-Z0-9]\{4\}\) *$/\1/p' | tail -n 1
}
