# Architecture

![The services of an installation](../assets/architecture.svg)

An installation is five services of `docker compose` on one computer (`docker-compose.yml`), on a private network of
their own:

| Service | Image | What it does |
| --- | --- | --- |
| `nginx` | `cybreath-nginx:local` (nginx 1.28 with the static files) | HTTPS on 443 (80 sends to 443), the static files with a cache of a year (their names carry a fingerprint), everything else to `app`; uploads up to 2 GB; the files of the recordings never served |
| `app` | `cybreath-app:local` | gunicorn (3 processes, Django and fastEIT loaded once with `--preload`): the pages; at its start the migrations and the setup code of a new installation |
| `worker` | `cybreath-app:local` | Process: one recording at a time, at most 4 GB of memory |
| `backup` | `cybreath-app:local` | every hour, a backup if one is due (see [Backups](../guide/backups.md)) |
| `db` | `postgres:17` | the database, and the queue of Process (`django.tasks` with django-tasks-db) |

`app`, `worker` and `backup` are the same image with three commands (`docker/entrypoint.sh`: `web`, `worker`,
`backup`). Only `nginx` publishes ports, and only on the address of `CYBREATH_LISTEN`.

## The data outside the containers

The containers are disposable: `docker compose down` removes them, and the data stay in folders of the computer
linked into them.

| Folder | Seen as | By |
| --- | --- | --- |
| `CYBREATH_DATA/files` | `/data` (the recordings in `/data/media`) | `app`, `worker`; `backup` read only |
| `CYBREATH_DATA/postgres` | the data folder of PostgreSQL | `db` |
| `CYBREATH_DATA/certs` | the certificate of nginx | `nginx`, read only |
| `CYBREATH_DATA/ca` | the certificate authority | no container: only the launcher, to make the certificate |
| `CYBREATH_BACKUPS` | `/backups` | `backup` |

The data folder carries a mark (`.cybreath`) and so does the folder of the backups (`.cybreath-backups`): without it a
container does not start (data), or the backups wait (backups), rather than writing into an empty folder left by a disk
not connected.

## The launcher

`Install or open CyBreath.command` calls `deploy/cybreath.sh`, which installs (`deploy/install.sh`), starts
(`deploy/start.sh`) or stops (`deploy/stop.sh`) the installation, with the windows of the system or the terminal
(`deploy/lib.sh`). Every start reads the address of the moment, makes a new certificate when the addresses changed (or
the certificate is missing or about two years old), and builds again what changed in the code. The settings of an installation are its `.env` (see [The installation](../admin/installation.md)).

## Development

Development runs without Docker: `./run.sh` starts Django's own server and the worker, on SQLite, with synthetic data
only (see [Development](development.md)).
