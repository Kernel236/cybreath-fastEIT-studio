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
[ -f "$ENV_FILE" ] || fail "CyBreath is not installed here yet: open the launcher (CyBreath.command) to install it."

data="$(env_get CYBREATH_DATA)"
[ -f "$data/files/.cybreath" ] || fail "The data folder of CyBreath is not there:
  $data
Is its disk connected? If the folder moved, write its new place in CYBREATH_DATA, in $ENV_FILE."
backups="$(env_get CYBREATH_BACKUPS)"
[ -d "$backups" ] || say "The folder of the backups is not there:
  $backups
Is its disk connected? CyBreath starts anyway; the backups wait for the folder."

# After an update of the app (git pull) its images are built again here; without internet, the ones already built.
echo "Building what changed..."
compose build || echo "CyBreath: the images could not be built again (no internet?): the ones already here are used."

hosts="$(current_hosts)"
new_certificate=""
if [ "$hosts" != "$(env_get CYBREATH_HOSTS)" ] || [ ! -f "$data/certs/cert.pem" ]; then
    echo "A certificate for: $hosts"
    make_certificate "$data" "$hosts"
    env_set CYBREATH_HOSTS "$hosts"
    new_certificate=1
fi

echo "Starting CyBreath..."
compose up -d --remove-orphans
[ -z "$new_certificate" ] || compose restart nginx  # a running nginx reads the new certificate only when restarted

echo "Waiting for CyBreath to answer..."
wait_until_up || fail "CyBreath does not answer at https://localhost/ after 3 minutes.
What its services say: docker compose logs (in $REPO)."

link="https://localhost/"
others=""
ip=""
if shared; then ip="$(local_ip)"; fi
[ -z "$ip" ] || others="
From the other computers of this network: https://$ip/"
certificate="The browser warns about the certificate, the first time on each computer: choose Advanced, then Proceed."
code=""
[ ! -f "$data/files/media/.setup_code" ] || code="$(setup_code)"

if [ -n "$code" ]; then
    open_browser "${link}setup/"
    say "CyBreath is running: $link$others

This is a new installation: the page that opened creates the administrator. It asks for this setup code:

    $code

$certificate"
else
    open_browser "$link"
    say "CyBreath is running: $link$others

$certificate"
fi
