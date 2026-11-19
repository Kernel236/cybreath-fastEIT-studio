# deploy/

The pieces of the launcher of an installation. **To install, start or stop CyBreath, double-click
`Install or open CyBreath.command`** in the folder of the app (after the installation, also CyBreath among your
applications). You do not run these files by hand, except `backup.sh` (a backup now, from a terminal in the folder of
the app):

| File | What it does |
| --- | --- |
| `cybreath.sh` | the launcher: installs the first time, then starts CyBreath, or offers to stop it |
| `install.sh` | the installation: a new one, or "Restore from backups" |
| `start.sh`, `stop.sh` | start and stop (the launcher calls them) |
| `backup.sh` | a backup now, besides the one of every day |
| `restore.sh` | the installation with "Restore from backups" already chosen |
| `lib.sh` | what the others share: the windows, the `.env`, Docker, the address of the computer |
| `test_postgres.sh` | for development: the tests of the app on PostgreSQL |

From a terminal, the same: `deploy/cybreath.sh`.
