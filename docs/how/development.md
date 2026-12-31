# Development

Python 3.12, Django 6.1, every library at a fixed version in `requirements.lock`. Development runs without Docker,
on SQLite, with synthetic data only.

```bash
uv venv --python 3.12
uv pip install --python .venv/bin/python --require-hashes -r requirements.lock   # the libraries
uv pip install --python .venv/bin/python --group dev --group docs                # the tools, the documentation
.venv/bin/python manage.py migrate
.venv/bin/python manage.py createsuperuser
.venv/bin/python manage.py demo_data --user <name>     # synthetic studies and recordings
./run.sh                                                # http://127.0.0.1:8000: the server and the worker
```

`run.sh` needs Linux with systemd (it keeps the worker in a memory limit with `systemd-run --user`); elsewhere run
`manage.py runserver` and `manage.py db_worker` in two terminals. The worker does not reload when the code changes (a
reload would kill an analysis in progress): after a change, Ctrl-C (the worker first ends the analysis in progress)
and `./run.sh` again.

## Tests and checks

```bash
.venv/bin/pytest                                        # the tests, on SQLite (a temporary database)
deploy/test_postgres.sh                                 # every test on PostgreSQL 17, in a throw-away container
deploy/preview.sh                                       # the windows of the installation, without installing
node --test "tests/js/*.test.js"                        # the rules of the interactive pages
.venv/bin/ruff check && .venv/bin/ruff format --check   # lint and format
.venv/bin/python manage.py makemigrations --check --dry-run
.venv/bin/mkdocs build --strict                         # this documentation (also built by the tests)
```

The tests use synthetic recordings made by `tests/conftest.py` (Dräger `.bin` files that breathe, with or without
pressure): the analysis is tested with fastEIT itself on them. Only the programs that live in the image of an
installation (`pg_dump`, `pg_restore`, `age`) have stand-ins in the tests, and are tried for real in a container.

## Conventions

- **No file of a patient in the repository**: not in `media/`, not in the tests, not in a commit.
- **All the analysis in fastEIT**: a change the app needs from the library is a pull request on fastEIT.
- **The libraries**: `requirements.lock` fixes the version and the hash of each one; the image of an installation, the
  CI and development install it. It is made from `pyproject.toml` with the command at its top, which keeps the
  versions already in the lock (`--upgrade-package <name>` moves one). A new numpy, scipy or fastEIT can change the
  last digits of the results, so a new lock is a change of its own, with all the tests.
- **One small commit per concept**; `dev` for the work, `main` for the releases, features on a branch.
- **Short hyphens** in texts and code (`-`, never the long dashes).
- **Nothing from the internet** in the pages of the app and of this documentation.
- **The documentation**: `.venv/bin/mkdocs serve` (http://127.0.0.1:8001) to read it while writing; the reference
  comes from the docstrings. Online, at https://kernel236.github.io/cybreath-fastEIT-studio/, the documentation of the last release (built from
  `main`).
