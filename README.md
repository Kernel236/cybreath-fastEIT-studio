# CyBreath - fastEIT Studio

A web app to analyse Electrical Impedance Tomography (EIT) studies with
[fastEIT](https://github.com/Kernel236/fastEIT). You upload the recordings of a study (reconstructed images: Dräger
`.bin`, Timpel exports), cut them into phases, review the breaths, approve, and export the tables for R or SPSS. All
the analysis is done by the fastEIT library; the app collects your choices and shows the results.

*Research use only - not a medical device.*

CyBreath runs on one computer, from Docker. You open it in the browser, on that computer only or also from the other
computers of the same network. The recordings and the database stay on that computer; the backups go, encrypted, to
a folder of your choice (better on another disk).

## What you need

- **Docker**: Docker Engine on Linux, Docker Desktop on a Mac. Docker Desktop is free for personal use, education
  and small organisations; a large organisation (more than 250 employees or 10 million dollars of revenue) needs a
  subscription.
- About 2 GB of disk for the images, plus the space of your recordings, twice (the app and its backups).
- An empty folder for the backups, better on another disk (for example an external SSD).
- Linux or macOS. Windows is not supported yet.
- Internet during the installation (Docker builds the app here); afterwards CyBreath works without a network.

## Install

1. Download the app: `git clone` this repository, or the zip of a release.
2. Double-click **`Install or open CyBreath.command`** in its folder. On a Mac it opens in the Terminal; on Linux the
   file manager asks whether to run it. Windows of the system ask the questions; without a screen, the terminal does.
3. Choose **New installation** (or **Restore from backups**: see below), then:
   - **who opens CyBreath**: *only this computer* (`https://localhost/`), or *also other computers* of the network (a
     demo, or a server for colleagues);
   - **the folder of the backups**: an empty folder, made for them;
   - **where to keep the key that opens the backups** (`cybreath-backup-key.txt`).
4. Docker builds the app (some minutes the first time), then the browser opens on the setup page: type the **setup
   code** that the window shows, and create the administrator. The administrator creates the accounts of the
   colleagues in Admin, and the studies they share.

The browser warns about the certificate the first time on each computer: choose *Advanced*, then *Proceed*. The
certificate is made by the installation itself (see [The certificate](#the-certificate)).

**Keep three copies of the key** in three places: the file, your password manager (it is one line of text), and a
printed sheet. Without the key the backups cannot be opened; whoever has it can open them.

Nothing is installed on the computer outside the folder of the app, except the images of Docker, the key, and the
entry *CyBreath* among the applications (the Linux menu, or `CyBreath.app` in the Applications of the Mac).

## Every day

Open **CyBreath** among your applications (or the same `Install or open CyBreath.command`):

- when it is stopped, it starts it and opens the browser;
- when it is running, it offers to stop it, or to leave it running.

The window also gives the address for the other computers (`https://<the IP of this computer>/` or
`https://<its name>.local/`) when CyBreath is open to the network. One CyBreath at a time runs on a computer.

## The settings

The installation writes its choices into the file **`.env`**, in the folder of the app; each setting is explained in
`.env.example`. To change one: change the `.env`, then open CyBreath again (stop it first, if it is running).

| Setting | What it is |
| --- | --- |
| `CYBREATH_LISTEN` | `127.0.0.1`: only this computer; `0.0.0.0`: also the network |
| `CYBREATH_DATA` | the folder of the database and of the recordings |
| `CYBREATH_BACKUPS` | the folder of the backups |
| `CYBREATH_HOSTS` | the addresses of this computer: written at every start, do not change it |

The `.env` holds the secrets of the installation: never in git, never sent to anybody.

## Backups

Once a day (CyBreath checks every hour, so a laptop that is off at night still gets its backup), in the folder of
the backups:

```text
.cybreath-backups            the mark of the folder: without it the disk is not connected
files/recordings/*.bin.age   each recording, encrypted once (they never change)
database/cybreath-*.tar.age  the database: all of the last 24 hours, then the last of each day, for 14 days
```

- **A backup now**: in a terminal, in the folder of the app, `deploy/backup.sh`.
- **The disk is not connected**: CyBreath starts without backups. Connect the disk, then open CyBreath again.
- The administrator reads the last backup at the bottom of *Recordings*, and a yellow band on every page when there
  has been no good backup for two days.

The backups are encrypted with [age](https://age-encryption.org): the installation keeps only the padlock (the public
key), so it can close the backups but never open them; the key stays with you.

## Restore

To bring the data of an installation to a new computer, or to start again after a fresh start:

1. On a computer where CyBreath is not installed (or after moving the folders `data` and `.env` of the old
   installation away), double-click `Install or open CyBreath.command` and choose **Restore from backups** (from a
   terminal: `deploy/restore.sh`).
2. Choose the folder of the backups, the day (the last one first), and the key. A summary says what that backup holds;
   confirm.
3. The database and the recordings come back; every recording is compared with the one uploaded, and every count with
   the backup. Log in with the accounts you had.

The new installation goes on with the same folder of backups and the same key.

## Update

1. Get the new version: `git pull` (or the zip of the new release).
2. Open CyBreath, choose *Stop it*, and open it again: the start builds again what changed (data and settings stay).

The version of fastEIT is fixed in `pyproject.toml`; a new version of fastEIT comes with an update of the app.

## The certificate

HTTPS needs a certificate. The installation makes a small certificate authority of its own (in `data/ca`, made once
and always reused) and, at every start, a certificate for the addresses of the moment. Browsers do not know this
authority, hence the warning. To remove the warning on a computer, add `data/ca/rootCA.pem` to the trusted
authorities of its browser (only on computers you trust: whoever has the authority's key could impersonate this
server).

On a server of a hospital, its IT gives a certificate of the hospital's authority, which browsers there already trust;
this setup is prepared with the IT.

## Stop and remove

- **Stop**: open CyBreath and choose *Stop it* (from a terminal: `deploy/stop.sh`). The data stay.
- **Remove**: stop it, then delete the folder of the app (the folder of the database belongs to PostgreSQL:
  `sudo rm -rf data`), the images (`docker image rm cybreath-app:local cybreath-nginx:local`), the entry among the
  applications, and, if you will never restore them, the backups and the key.

## For developers

Python 3.12, Django 6.1, fastEIT pinned in `pyproject.toml`. Development runs without Docker, on SQLite, with
synthetic data only:

```bash
uv venv --python 3.12
uv pip install --python .venv/bin/python -r pyproject.toml --group dev
.venv/bin/python manage.py migrate
.venv/bin/python manage.py createsuperuser
.venv/bin/python manage.py demo_data --user <name>     # synthetic studies and recordings
./run.sh                                                # http://127.0.0.1:8000, the server and the worker
.venv/bin/pytest                                        # the tests
deploy/test_postgres.sh                                 # the tests on PostgreSQL, in a throw-away container
node --test "tests/js/*.test.js"                        # the rules of the pages in JavaScript
.venv/bin/ruff check && .venv/bin/ruff format --check
```

No file of a patient ever goes into the repository: not in `media/`, not in the tests, not in a commit.

## Licence

Not chosen yet.
