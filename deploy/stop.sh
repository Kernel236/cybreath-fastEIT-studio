#!/bin/bash
# Stop CyBreath: its services end, the data stay where they are (CYBREATH_DATA). A Process still running stops too:
# its recording can be processed again later.
set -euo pipefail
. "$(dirname "$0")/lib.sh"

need_docker
[ -f "$ENV_FILE" ] || fail "CyBreath is not installed here."

echo "Stopping CyBreath..."
compose down

say "CyBreath is stopped. The data stay in:
  $(env_get CYBREATH_DATA)

To start it again: CyBreath, in the menu of the applications (or CyBreath.command, in the folder of the app)."
