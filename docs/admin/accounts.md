# Accounts and studies

The administrator manages the accounts and the studies in **Admin** (in the top bar, for the administrator only).

## Accounts

*Users*, *Add user*: a name and a password, which the colleague can change later. An account marked *superuser* is an
administrator: it sees every study and every recording, and manages the others.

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
