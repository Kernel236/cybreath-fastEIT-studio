# Reference

Generated from the docstrings of the code (mkdocstrings): each page is the module as it is. The rules that tie them
together are in [How it works](../index.md).

| Module | What it does |
| --- | --- |
| [`cybreath.models`](models.md) | The tables of the app: studies, members, patients, recordings, segments, analyses, their tables of results, the backups; the states of a recording and the rules of who sees and who deletes. |
| [`cybreath.fasteit_bridge`](fasteit_bridge.md) | The only module that calls fastEIT: it reads a file, gives the pages its signals and images, and runs the whole analysis of a recording. |
| [`cybreath.processing`](processing.md) | Process: from the database to fastEIT and back, in the worker; the analysis saved in one transaction. |
| [`cybreath.review`](review.md) | What the pages Review the breaths and Results show, read from the tables fastEIT wrote. |
| [`cybreath.export`](export.md) | The rule of the export: which recordings, which tables and columns, the zip and its README. |
| [`cybreath.backup`](backup.md) | The backups of an installation: each recording once, the database every day, encrypted with the padlock. |
| [`cybreath.restore`](restore.md) | A backup put back into a new installation, every recording and every count checked. |
| [`cybreath.importing`](importing.md) | From a file to a recording: its fingerprint, the duplicates, the generated name, the header read by fastEIT. |
| [`cybreath.forms`](forms.md) | The forms of the pages, and the checks of what the pages send back. |
| [`cybreath.views`](views.md) | The pages and the answers of the app (HTML, the pieces of HTMX, the JSON of the interactive pages, the files). |
