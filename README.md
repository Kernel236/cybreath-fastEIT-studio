<!-- markdownlint-disable-next-line MD041 - the banner, with the name, comes first on purpose -->
![CyBreath - fastEIT Studio](docs/assets/banner.svg)

| | |
| :--- | :--- |
| **Status** | ![Stable](https://img.shields.io/badge/Status-Stable-brightgreen) |
| **Citation** | [![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25819417.svg)](https://doi.org/10.5281/zenodo.25819417) |
| **License** | [![Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue)](LICENSE) |
| **Python** | ![Python](https://img.shields.io/badge/Python-3.12%20to%203.14-blue) |
| **Django** | ![Django](https://img.shields.io/badge/Django-6.1-blue) |
| **fastEIT** | ![fastEIT](https://img.shields.io/badge/fastEIT-1.0.0-blue) |
| **Docs** | [![Docs](https://github.com/Kernel236/cybreath-fastEIT-studio/actions/workflows/docs.yml/badge.svg?branch=main)](https://kernel236.github.io/cybreath-fastEIT-studio/) |
| **CI** | [![Tests](https://github.com/Kernel236/cybreath-fastEIT-studio/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/Kernel236/cybreath-fastEIT-studio/actions/workflows/tests.yml) [![Lint](https://github.com/Kernel236/cybreath-fastEIT-studio/actions/workflows/lint.yml/badge.svg?branch=main)](https://github.com/Kernel236/cybreath-fastEIT-studio/actions/workflows/lint.yml) |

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

Python 3.12, Django 6.1, every library at a fixed version in `requirements.lock`; development runs without Docker,
on SQLite, with synthetic data only. See `docs/how/development.md`.

```bash
uv pip install --python .venv/bin/python --require-hashes -r requirements.lock   # the libraries
uv pip install --python .venv/bin/python --group dev --group docs                # the tools, the documentation
./run.sh                     # http://127.0.0.1:8000 (Linux with systemd: server and worker together)
.venv/bin/pytest             # the tests
.venv/bin/mkdocs serve       # this documentation, http://127.0.0.1:8001
```

No file of a patient ever goes into this repository.

## Citing

The analysis is fastEIT's: cite fastEIT with the version every export writes in its `README.txt`, and its DOI,
[10.5281/zenodo.25733369](https://doi.org/10.5281/zenodo.25733369). To cite the app, use
[CITATION.cff](CITATION.cff) (on GitHub, "Cite this repository").

For version 1.0.0: Del Signore R. CyBreath - fastEIT Studio (version 1.0.0) [software]. Zenodo; 2026.
DOI: 10.5281/zenodo.25819418. All versions: DOI: 10.5281/zenodo.25819417.

## Author and AI assistance

CyBreath - fastEIT Studio is designed and maintained by Riccardo Del Signore: what the app does, its screens and its
rules, and the review of every change are his. He wrote part of the code; the rest was written with an AI coding
assistant (Claude, Anthropic, through Claude Code) under his direction.

## Contributing

Contributions are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). This project follows the
[Contributor Covenant](CODE_OF_CONDUCT.md) code of conduct.

## License

Copyright 2026 Riccardo Del Signore. Licensed under the Apache License 2.0 - see [LICENSE](LICENSE) and
[NOTICE](NOTICE). Security: [SECURITY.md](SECURITY.md).

*Research use only - not a medical device.*
