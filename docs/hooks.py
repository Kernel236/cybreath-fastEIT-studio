"""The hooks of the documentation (mkdocs.yml, hooks): the logo of the app brought into the site from the app itself,
so it stays one file in the whole project.

The reference does not need Django: mkdocstrings (griffe) reads the code of the app without importing it.
"""

from pathlib import Path

from mkdocs.structure.files import File

LOGO = Path(__file__).resolve().parent.parent / "cybreath" / "static" / "cybreath" / "logo.svg"


def on_files(files, config):
    files.append(File.generated(config, "assets/logo.svg", abs_src_path=str(LOGO)))
    return files
