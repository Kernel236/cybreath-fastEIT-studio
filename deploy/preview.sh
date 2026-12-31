#!/bin/bash
# The windows of the installation, without installing: the questions of install.sh in the windows of this computer
# (macOS, KDE, zenity, or the terminal with CYBREATH_UI=text), then its last window. Nothing is installed or written:
# no Docker, no .env, no folder, no key. For whoever changes the texts of the installation.
#   deploy/preview.sh             a new installation
#   deploy/preview.sh --restore   the questions of a restore
set -euo pipefail
. "$(dirname "$0")/lib.sh"
data="${CYBREATH_DATA:-$REPO/data}"
cancelled="Preview closed: nothing was changed."

# The block of the questions, as install.sh has it (from restoring="" to the .env.tmp): only variables, no files.
eval "$(sed -n '/^restoring=""$/,/# The settings go in a .env.tmp/p' "$REPO/deploy/install.sh")"

notify "Preparing CyBreath: the first time it takes a few minutes. A window will say when it is ready."
if [ -n "$restoring" ]; then
    say "CyBreath is installed, with the data of the backup.

(Here, what the backup of $day holds.)

New backups go to $backups, with the same key.

Log in with the account you had. Next time, open CyBreath from your applications."
else
    say "CyBreath is installed.

The backups: $backups
Their key: $key

Copy the key to a USB stick or a password manager: without it the backups cannot be opened.

Next time, open CyBreath from your applications."
fi
say "That was the preview: nothing was installed or written."
