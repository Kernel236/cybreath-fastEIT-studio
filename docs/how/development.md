# Development

Python 3.12, Django 6.1, fastEIT fixed in `pyproject.toml`. Development runs without Docker, on SQLite, with
synthetic data only.

```bash
uv venv --python 3.12
uv pip install --python .venv/bin/python -r pyproject.toml --group dev --group docs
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
- **One small commit per concept**; `dev` for the work, `main` for the releases, features on a branch.
- **Short hyphens** in texts and code (`-`, never the long dashes).
- **Nothing from the internet** in the pages of the app and of this documentation.
- **The documentation**: `.venv/bin/mkdocs serve` (http://127.0.0.1:8001) to read it while writing; the reference
  comes from the docstrings.
