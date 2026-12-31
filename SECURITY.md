# Security

An installation of CyBreath holds the recordings of the patients of a study. Report a vulnerability privately, never
in a public issue.

## Reporting a vulnerability

Use the private reporting of GitHub: the tab *Security* of this repository, then *Report a vulnerability*. Say what you
found and how to reproduce it, with synthetic data only: never send a recording or any data of a patient.

## Supported versions

Only the latest release receives fixes. How to update an installation: `docs/guide/update.md`.

## How CyBreath protects the data

Accounts and studies, HTTPS, the encrypted backups, what never leaves the computer: `docs/admin/security.md`.

## The security check of 1.0.0

Before version 1.0.0 the code was reviewed, and an installation with synthetic data was tested from the network,
along the OWASP Top 10:2025, with the help of AI models (Claude, by Anthropic). The important problems found, and
most of the small ones, were fixed before the release; what was checked, and what was not, is in
`docs/admin/security.md`. This is not an independent security audit, and the app is not certified or compliant with
any standard.
