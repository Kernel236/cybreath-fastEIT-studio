# Update

1. **Make a backup first**: in a terminal, in the folder of the app, `deploy/backup.sh`. The start after an update
   changes the database to the new version (its migrations).
2. **Get the new version**: `git pull` in the folder of the app. Never unpack a new zip over the folder: on the Mac
   "Replace" would take away the folder `data` and the `.env` with it. Never download the new version into another
   folder either: one CyBreath per computer, and a second folder refuses to install or start while the first is
   installed or running.
3. **Open CyBreath, choose *Stop it*, and open it again.** The start builds again what changed (internet is needed
   for this); the data and the settings stay.

Each update leaves the images of before on the disk of Docker: `docker image prune` removes those no longer used.

The version of fastEIT is fixed by the app: a new version of fastEIT comes with an update of the app, and its notes
say when the recordings must be processed again (tick them in the table, then *Process*). The approved ones stay
approved if their results do not change; the others are to review again. Every analysis remembers the version of
fastEIT that made it, and the export writes it.
