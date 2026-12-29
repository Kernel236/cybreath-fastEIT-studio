<!-- markdownlint-disable-next-line MD041 - the banner, with the name, comes first on purpose -->
![CyBreath - fastEIT Studio](docs/assets/banner.svg)

| | |
| :--- | :--- |
| **Status** | ![Alpha](https://img.shields.io/badge/Status-Alpha-orange) |
| **License** | ![Not chosen yet](https://img.shields.io/badge/License-not_chosen_yet-lightgrey) |
| **Python** | ![Python](https://img.shields.io/badge/Python-3.12%20to%203.14-blue) |
| **Django** | ![Django](https://img.shields.io/badge/Django-6.1-blue) |
| **fastEIT** | ![fastEIT](https://img.shields.io/badge/fastEIT-1.0.0-blue) |
| **Docs** | in `docs/`: `.venv/bin/mkdocs serve`, then <http://127.0.0.1:8001/> |
| **CI** | [![Tests](https://github.com/Kernel236/cybreath-fastEIT-studio/actions/workflows/tests.yml/badge.svg)](https://github.com/Kernel236/cybreath-fastEIT-studio/actions/workflows/tests.yml) [![Lint](https://github.com/Kernel236/cybreath-fastEIT-studio/actions/workflows/lint.yml/badge.svg)](https://github.com/Kernel236/cybreath-fastEIT-studio/actions/workflows/lint.yml) |

A web app for the Electrical Impedance Tomography (EIT) recordings of a clinical study: from the files of the device
to tables ready for statistical analysis. All the analysis is done by the
[fastEIT](https://github.com/Kernel236/fastEIT) library; CyBreath collects the choices of the researcher and shows the
results.

![Review the breaths of a PEEP trial](docs/assets/screens/review-peep-trial.webp)

## What it does

| | |
| --- | --- |
| Studies | studies with their members and patients (codes, never names); each person sees only the recordings of their studies |
| Upload | Dräger `.bin` and Timpel exports, one by one, or the `.bin` files of a whole folder; the same file twice is refused |
| Segment | the recording on a timeline: tidal phases, PEEP trial phases, exclusions; the image at any moment |
| Process | fastEIT finds every breath, checks it, and computes the indices of each phase, in the background |
| Review | every breath (used, valid, flagged, excluded), the steps of a PEEP trial, where the pressures were read; exclude, correct, process again |
| Results | the indices of each phase with their figures; approve |
| Export | the approved recordings as CSV tables ready for statistical analysis: recordings, breaths, PEEP steps |
| Installation | one computer with Docker, installed with a double click; HTTPS; PostgreSQL; daily encrypted backups and a checked restore |

## Install

You need Docker (Docker Engine on Linux, Docker Desktop on a Mac), Linux or macOS, and a disk for the backups, better
an external one.

1. Download this folder with `git clone` (the updates come with `git pull`).
2. Double-click **`CyBreath.command`**.
3. Choose *New installation*, who opens CyBreath (only this computer, or the network too) and the disk of the backups.
   The key that opens them goes in your home folder.
4. The browser opens: choose *Advanced* and *Proceed* on the warning of the certificate, type the setup code the window
   shows, and create the administrator.

**Keep three copies of the key** of the backups (`cybreath-backup-key.txt`, in your home folder): the file, your
password manager, a printed sheet. Without it the backups cannot be opened.

Every day, open **CyBreath** among your applications: it starts it, or offers to stop it. The whole guide (backups,
restore, update, problems) is in the documentation, in `docs/`.

## For developers

Python 3.12, Django 6.1, fastEIT fixed in `pyproject.toml`; development runs without Docker, on SQLite, with synthetic
data only. See `docs/how/development.md`.

```bash
uv pip install --python .venv/bin/python -r pyproject.toml --group dev --group docs
./run.sh                     # http://127.0.0.1:8000 (Linux with systemd: server and worker together)
.venv/bin/pytest             # the tests
.venv/bin/mkdocs serve       # this documentation, http://127.0.0.1:8001
```

No file of a patient ever goes into this repository.

*Research use only - not a medical device.*
