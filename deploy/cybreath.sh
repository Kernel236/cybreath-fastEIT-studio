#!/bin/bash
# The launcher of CyBreath (CyBreath.command, and CyBreath in the menu of the applications on Linux):
#   - not installed yet: the installation (install.sh);
#   - running, at the addresses of the moment: open it, or stop it (stop.sh);
#   - otherwise (stopped, or the network changed): start it (start.sh).
set -euo pipefail
. "$(dirname "$0")/lib.sh"

[ -f "$ENV_FILE" ] || exec "$REPO/deploy/install.sh"
need_docker

if is_running && [ "$(current_hosts)" = "$(env_get CYBREATH_HOSTS)" ]; then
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
