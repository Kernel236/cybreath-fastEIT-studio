"""The documentation site (MkDocs Material, like fastEIT's): it is built with --strict (a broken link or reference stops
it), it takes nothing from the internet when read locally, and its links work when site/index.html is opened as a
file. Skipped where the group docs of pyproject.toml is not installed.
"""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("mkdocs")

ROOT = Path(__file__).resolve().parent.parent
# Never fetched by a page of the site: it is read without a network, and it says nothing to anybody about its reader.
EXTERNAL = ("fonts.googleapis", "fonts.gstatic", "unpkg.com", "jsdelivr", "cdnjs", "//cdn.")


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    """The site built once, as `mkdocs build --strict` builds it, in an environment that looks like an installation:
    the documentation never depends on one (no .env, no PostgreSQL: the reference reads the code without running it)."""
    folder = tmp_path_factory.mktemp("site")
    env = {**os.environ, "CYBREATH_HOSTS": "cybreath.example", "POSTGRES_HOST": "db"}
    done = subprocess.run(
        [sys.executable, "-m", "mkdocs", "build", "--strict", "--site-dir", str(folder)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    return folder


def pages(site, *suffixes):
    return [path for path in site.rglob("*") if path.suffix in suffixes]


def test_the_site_is_built_and_has_the_logo(site):
    assert (site / "index.html").is_file()
    assert (site / "assets" / "logo.svg").read_text() == (ROOT / "cybreath/static/cybreath/logo.svg").read_text()


def test_no_resource_comes_from_the_internet(site):
    found = [
        f"{path.relative_to(site)}: {host}"
        for path in pages(site, ".html", ".css")
        for host in EXTERNAL
        if host in path.read_text(errors="ignore")
    ]

    assert found == []


def test_the_links_work_from_the_files(site):
    # Opened as files (site/index.html), a link to a folder shows a listing, not the page: every one ends in .html.
    to_folders = [
        f"{path.relative_to(site)}: {href}"
        for path in pages(site, ".html")
        for href in re.findall(r'href="([^"#?]+)', path.read_text())
        if not href.startswith(("http:", "https:", "mailto:", "data:")) and (href.endswith("/") or href in {".", ".."})
    ]

    assert to_folders == []


def test_the_site_holds_the_documentation_not_its_machinery(site):
    assert pages(site, ".py", ".pyc") == []  # docs/hooks.py builds the site, it is not part of it


def test_the_reference_comes_from_the_code(site):
    # A function renamed or removed in the code stops the build (--strict), it never leaves a page empty.
    models = (site / "reference" / "models.html").read_text()
    bridge = (site / "reference" / "fasteit_bridge.html").read_text()

    assert "visible_to" in models and "deletable_by" in models
    assert "process_recording" in bridge


def test_the_guide_shows_the_app():
    # Every screenshot is in a page: none forgotten in docs/assets/screens (they weigh in the repository).
    pages_text = "".join(path.read_text() for path in (ROOT / "docs").rglob("*.md"))
    screens = (ROOT / "docs" / "assets" / "screens").glob("*.webp")
    unused = [path.name for path in screens if path.name not in pages_text]

    assert unused == []


def test_the_readme_speaks_as_the_landing():
    # The exports are "ready for statistical analysis", as the landing says: never tied to one program.
    readme = (ROOT / "README.md").read_text()

    assert "statistical analysis" in readme and "SPSS" not in readme
