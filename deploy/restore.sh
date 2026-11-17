#!/bin/bash
# Bring here the data of another installation from its backups: the installation with "Restore from backups" already
# chosen (install.sh says the steps). Only on a computer where CyBreath is not installed yet.
exec "$(dirname "$0")/install.sh" --restore
