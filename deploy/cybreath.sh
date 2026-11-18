#!/bin/bash
# The launcher of CyBreath ("Install or open CyBreath.command" in the folder of the app, and CyBreath in the menu of the applications on Linux):
#   - not installed yet: the installation (install.sh);
#   - running, at the addresses of the moment, with its backups: open it, or stop it (stop.sh);
#   - otherwise (stopped, the network changed, the disk of the backups connected since): start it (start.sh).
set -euo pipefail
. "$(dirname "$0")/lib.sh"

[ -f "$ENV_FILE" ] || exec "$REPO/deploy/install.sh"
need_docker

if is_running && [ "$(current_hosts)" = "$(env_get CYBREATH_HOSTS)" ] && { backups_running || ! backups_ready; }; then
    others="$(links_for_others)"
    [ -z "$others" ] || others="
From the other computers of this network: $others"
    if ask "CyBreath is running: https://localhost/ (on this computer).$others

Stop it?" "Stop it" "Leave it running"; then
        exec "$REPO/deploy/stop.sh"
    fi
    open_browser "https://localhost/"
else
    exec "$REPO/deploy/start.sh"
fi
