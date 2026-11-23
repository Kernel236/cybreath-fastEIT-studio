# Accounts and studies

The administrator manages the accounts and the studies in **Admin** (in the top bar, for the administrator only).

## Accounts

*Users*, *Add user*: a name and a first password. Each person then changes it alone: a click on their name, at the
top of every page (the old password, then the new one twice). A forgotten password is set again here by the
administrator. An account with *Staff status* and *Superuser status* is an administrator (both are needed): it opens
Admin, sees every study and every recording, reads the state of the backups, and manages the others. The first
administrator, made at the first opening, has both.

## Studies

*Studies*, *Add study*: a name, a description, the [settings of the analysis](study-settings.md), and below:

- **the members**, each with a role:
  - *Member*: sees every recording of the study, segments, reviews, approves and exports them;
  - *Study lead*: as a member, and can also delete or move to another study any recording of the study;
- **the patients**: their codes in the study (for example `P01`). Never names: the code is what the export writes.

## Who sees what

| | sees | deletes or moves |
| --- | --- | --- |
| a member | the recordings of their studies, and the files they uploaded without a study | the recordings they uploaded |
| a study lead | the same | also every recording of the studies they lead |
| the administrator | everything | everything |

A recording of another study is not even found: its address answers "Page not found". Deleting a recording deletes
its file, its phases and its results.
