# About

**CyBreath - fastEIT Studio** is the web app of [fastEIT](https://kernel236.github.io/fastEIT/1.0/), a Python library
for EIT recordings: fastEIT does the analysis, CyBreath organises a study around it.

*Research use only - not a medical device.* No function of CyBreath suggests a clinical decision.

## Citing

The methods are fastEIT's: cite fastEIT, with the version of fastEIT that every export writes in its `README.txt` and
its tables, and its DOI, [10.5281/zenodo.25733369](https://doi.org/10.5281/zenodo.25733369) (all the versions; each
version has its own DOI on Zenodo). To cite the app, use the file `CITATION.cff` of its repository (on GitHub,
"Cite this repository"), or its DOI on Zenodo: [10.5281/zenodo.25819418](https://doi.org/10.5281/zenodo.25819418) for version 1.0.0,
[10.5281/zenodo.25819417](https://doi.org/10.5281/zenodo.25819417) for all the versions. A paper on the software is in preparation.

## Author and AI assistance

CyBreath - fastEIT Studio is designed and maintained by Riccardo Del Signore: what the app does, its screens and its
rules, and the review of every change are his. He wrote part of the code; the rest was written with an AI coding
assistant (Claude, Anthropic, through Claude Code) under his direction.

## Licence

Copyright 2026 Riccardo Del Signore. Licensed under the Apache License 2.0 (the files `LICENSE` and `NOTICE`
of the repository). The page [Security and privacy](admin/security.md) says how CyBreath protects the data.

## Built with

[Django](https://www.djangoproject.com/), [fastEIT](https://github.com/Kernel236/fastEIT),
[PostgreSQL](https://www.postgresql.org/), [nginx](https://nginx.org/), [HTMX](https://htmx.org/),
[Plotly.js](https://plotly.com/javascript/), [age](https://age-encryption.org) for the backups, and
[MkDocs](https://www.mkdocs.org/) with [Material](https://squidfunk.github.io/mkdocs-material/) for this
documentation.
