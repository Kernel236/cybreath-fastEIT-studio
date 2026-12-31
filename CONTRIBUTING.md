# Contributing to CyBreath - fastEIT Studio

Every contribution is welcome - a bug report, a fix, a clearer page of the documentation, or just a question. If you
are unsure whether your idea fits, open an issue and let's talk about it.

## Never the data of a patient

Not in an issue, a pull request, a test or a screenshot: no recording, no export, no name, no date of a patient.
Show the problem with synthetic data (`manage.py demo_data --user <name>` makes some).

A security problem is reported privately, never in an issue: see [SECURITY.md](SECURITY.md).

## Reporting bugs

Open a GitHub issue with:

- the version of CyBreath and of fastEIT (both are written in the `README.txt` of every export);
- how the app runs (an installation with Docker, or development) and the system (Linux, macOS, Windows);
- what you did, what you expected and what you saw.

## The analysis belongs to fastEIT

Every number of the results comes from the [fastEIT](https://github.com/Kernel236/fastEIT) library: a question about a
result, or a new analysis, is an issue or a pull request on fastEIT. The app collects the choices of the researcher,
calls the library and shows its results.

## Development setup

```bash
git clone https://github.com/Kernel236/cybreath-fastEIT-studio.git
cd cybreath-fastEIT-studio
uv venv --python 3.12
uv pip install --python .venv/bin/python --require-hashes -r requirements.lock   # the libraries
uv pip install --python .venv/bin/python --group dev --group docs                # the tools, the documentation
```

Running the app, the tests on PostgreSQL and the conventions of the project:
[docs/how/development.md](docs/how/development.md).

## Before a pull request

```bash
.venv/bin/pytest                                        # the tests (they also build the documentation)
node --test "tests/js/*.test.js"                        # the rules of the interactive pages
.venv/bin/ruff check && .venv/bin/ruff format --check   # lint and format
.venv/bin/python manage.py makemigrations --check --dry-run
```

GitHub Actions runs the same checks, the tests also on PostgreSQL 17, on every pull request to `dev` or `main`.

## Pull request process

Please open a GitHub issue to discuss your idea before opening a PR.

1. Fork the repository and create a branch from `dev`
2. Make your changes with tests
3. Ensure the checks above pass locally
4. Open a PR targeting `dev` (not `main`)
5. Describe what changed and why

## Code of Conduct

This project follows the [Contributor Covenant](CODE_OF_CONDUCT.md).
