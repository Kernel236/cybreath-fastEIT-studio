"""The hooks of the documentation (mkdocs.yml, hooks): Django set up for the reference generated from the code, and the
logo of the app brought into the site from the app itself, so it stays one file in the whole project."""

import os
import sys
from pathlib import Path

from mkdocs.structure.files import File

ROOT = Path(__file__).resolve().parent.parent
LOGO = ROOT / "cybreath" / "static" / "cybreath" / "logo.svg"


def on_config(config):
    """The settings of development, whatever the environment: never an installation (its .env, its PostgreSQL)."""
    for name in ("CYBREATH_HOSTS", "CYBREATH_SECRET_KEY", "POSTGRES_HOST"):
        os.environ.pop(name, None)
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
    if str(ROOT) not in sys.path:  # `mkdocs` starts from .venv/bin: the project is not on the path by itself
        sys.path.insert(0, str(ROOT))
    import django

    django.setup()  # the models of the app can be imported, as the reference does
    return config


def on_files(files, config):
    files.append(File.generated(config, "assets/logo.svg", abs_src_path=str(LOGO)))
    return files
