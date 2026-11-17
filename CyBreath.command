#!/bin/bash
# Double-click to install CyBreath, start it or stop it. On the Mac it opens in the Terminal. After the installation
# CyBreath is also among the applications, with its icon (the menu on Linux, Applications and the Dock on the Mac).
exec "$(dirname "$0")/deploy/cybreath.sh"
