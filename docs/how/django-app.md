# The Django app

One Django project (`config/`) with one app (`cybreath/`). Each module has one job; the
[Reference](../reference/index.md) is generated from their docstrings.

| Module | Its job |
| --- | --- |
| `models.py` | the tables, the states of a recording, the rules of who sees and who deletes |
| `views/` | the pages and the answers of the app, one module per page (`table`, `recording`, `segment`, `review`,
`results`, `export`, `process`, `setup`) and `common` for what they share |
| `forms.py` | the forms, and the checks of what the pages send back |
| `importing.py` | from a file to a recording |
| `fasteit_bridge.py` | the only module that calls fastEIT |
| `processing.py`, `tasks.py` | Process, in the worker |
| `review.py` | what the pages Review the breaths and Results show |
| `export.py` | the rule of the export |
| `backup.py`, `restore.py` | the backups of an installation, and their restore |
| `context_processors.py` | the state of the backups, on every page of the administrator |
| `middleware.py` | the login for every page; a request of HTMX after the session expired reloads the whole page |

## The rules the code keeps

- **All the analysis is done by fastEIT.** The app collects the choices of the user (files, phases, exclusions,
  information, settings), calls the library through `fasteit_bridge.py` only, and shows its results. No index, no
  rule of a breath, is computed in the app: the names of the signals and the rules of the missing data come from the
  constants of fastEIT. The version of fastEIT is fixed in `pyproject.toml`, and every analysis records it.
- **Every view starts from `Recording.objects.visible_to(user)`**, never from `get(pk=...)`: a recording of another
  study is "not found". Deleting and moving start from `deletable_by(user)`.
- **What a page sends is checked again on the server.** The Segment page sends only its segments back; the server
  checks their spans, their names, and the phases that overlap.
- **The names typed by users stay text** in every page (`json_script`, `textContent`, and the text of the plots).
- **No CDN**: HTMX and Plotly.js are static files of the app; the app works without a network.

## The pages

- **Server-rendered HTML** for most pages, with Django templates.
- **HTMX** in the table of the recordings: the filters, the information of a row and its notes change in place, and
  while a recording is processed the table asks for itself every 5 seconds, with its filters. The notes in the header of Segment, Review and Results too. The server answers with pieces of template (Django's
  template partials), never with JSON.
- **JavaScript modules** for the interactive pages (Segment, Review the breaths, Results): they ask the server for JSON
  (the signals, one image at a time, the breaths) and draw with Plotly. Their rules are pure functions in their own
  modules (`*_rules.js`), tested with `node --test`.
- **Static files with a fingerprint in their names** (`ManifestStaticFilesStorage`) in an installation: the browser
  keeps them a year and never runs an old JavaScript.

## Settings

`config/settings.py` reads everything from the environment (the `.env` of an installation). Without it, development:
SQLite, `DEBUG` on, the folder `media/`. Any sign of an installation (its addresses, its key, its PostgreSQL) turns
`DEBUG` off, and the container refuses to start with it on.
