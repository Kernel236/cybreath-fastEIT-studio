#!/bin/bash
# Start CyBreath (the launcher calls it; or, in a terminal: deploy/start.sh). Every time:
#   1. the checks: Docker, the .env, the disk of the data (and of the backups);
#   2. the addresses of the moment (the IP changes from one network to the next): when they changed, a new certificate
#      and the new CYBREATH_HOSTS in the .env;
#   3. docker compose: it builds again only what changed (after an update of the app), then starts the services;
#   4. the wait, the browser, the link (and, on a new installation, the setup code).
set -euo pipefail
. "$(dirname "$0")/lib.sh"

need_docker
refuse_if_elsewhere
[ -f "$ENV_FILE" ] || fail "CyBreath is not installed here yet: double-click 'CyBreath.command', in the folder of the app."

data="$(env_get CYBREATH_DATA)"
[ -f "$data/files/.cybreath" ] || fail "The data folder of CyBreath is not there:
  $data
Is its disk connected? If the folder moved, write its new place in CYBREATH_DATA, in $ENV_FILE."
backups="$(env_get CYBREATH_BACKUPS)"
without_backups=""
if ! backups_ready; then
    # Docker would put an empty folder in place of the disk: CyBreath starts without the backups, and the app warns.
    without_backups="--scale backup=0"
    say "The folder of the backups is not there:
  $backups
Is its disk connected? CyBreath starts anyway, without backups. Connect the disk, then open CyBreath again."
fi

# After an update of the app (git pull) its images are built again here; without internet, the ones already built.
echo "Building what changed: after an update this can take a few minutes..."
compose build ||
    echo "CyBreath: the images could not be built again, so the version already here starts, not the update. Why is in the lines above (without internet this is expected)."

hosts="$(current_hosts)"
new_certificate=""
# A new certificate when the addresses change, and every two years (a certificate of mkcert lasts about 27 months).
if [ "$hosts" != "$(env_get CYBREATH_HOSTS)" ] || [ ! -f "$data/certs/cert.pem" ] ||
    [ -n "$(find "$data/certs/cert.pem" -mtime +700 2>/dev/null)" ]; then
    echo "A certificate for: $hosts"
    make_certificate "$data" "$hosts"
    env_set CYBREATH_HOSTS "$hosts"
    new_certificate=1
fi

echo "Starting CyBreath..."
# shellcheck disable=SC2086 # without_backups is empty or two words
compose up -d --remove-orphans $without_backups
[ -z "$new_certificate" ] || compose restart nginx  # a running nginx reads the new certificate only when restarted

echo "Waiting for CyBreath to answer..."
wait_until_up || fail "CyBreath does not answer at https://localhost/ after 3 minutes.
What its services say: docker compose logs (in $REPO)."

link="https://localhost/"
others="$(links_for_others)"
[ -z "$others" ] || others="
From the other computers of this network: $others"
certificate="The first time on each computer the browser warns about the certificate: choose Advanced, then Proceed."
code="$(pending_setup_code)"

if [ -n "$code" ]; then
    open_browser "${link}setup/"
    say "CyBreath is ready: $link$others

In the page that opened, create the administrator with this setup code:

    $code

$certificate"
else
    open_browser "$link"
    say "CyBreath is ready: $link$others

$certificate"
fi
