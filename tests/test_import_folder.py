"""manage.py import_folder: a folder of the server, with its subfolders, and the same rules as the upload page."""

import io

import pytest
from django.core.management import CommandError, call_command

from cybreath.models import Recording, Study, StudyMembership

pytestmark = pytest.mark.django_db


@pytest.fixture
def folder(tmp_path, synthetic_bin):
    """A folder like the one of a study: two .bin in patient subfolders, a .eit, a .asc and a note."""
    root = tmp_path / "study_folder"
    (root / "P01").mkdir(parents=True)
    (root / "P02").mkdir()
    synthetic_bin("one.bin").rename(root / "P01" / "P01_T0.bin")
    synthetic_bin("two.bin", ventilator=False).rename(root / "P02" / "P02_T0.bin")
    (root / "P01" / "P01_T0.eit").write_bytes(b"not a real eit")
    (root / "P01" / "P01_T0.asc").write_text("signals only")
    (root / "notes.txt").write_text("a note")
    return root


def run_import(*args):
    output = io.StringIO()
    call_command("import_folder", *args, stdout=output)
    return output.getvalue()


def test_the_bin_files_of_the_subfolders_go_into_the_study(user, study, folder):
    StudyMembership.objects.create(study=study, user=user)

    output = run_import(str(folder), "--user", "riccardo", "--study", "SPARK")

    assert sorted(Recording.objects.values_list("filename", flat=True)) == ["P01_T0.bin", "P02_T0.bin"]
    assert set(Recording.objects.values_list("study__name", flat=True)) == {"SPARK"}
    assert "2 of 2 files imported into SPARK" in output  # the .eit, .asc and .txt are left out


def test_without_a_study_they_are_unassigned(user, folder):
    run_import(str(folder), "--user", "riccardo")

    assert not Recording.objects.exclude(study=None).exists()


def test_running_it_again_imports_only_what_is_missing(user, folder):
    run_import(str(folder), "--user", "riccardo")

    output = run_import(str(folder), "--user", "riccardo")

    assert Recording.objects.count() == 2
    assert "Already uploaded" in output
    assert "0 of 2 files imported" in output


def test_with_eit_the_eit_files_are_tried_too(user, folder):
    output = run_import(str(folder), "--user", "riccardo", "--with-eit")

    assert "P01_T0.eit" in output  # tried: this synthetic one cannot be read, a real one would be kept
    assert "P01_T0.asc" not in output


def test_a_file_fasteit_cannot_read_does_not_stop_the_others(user, folder):
    (folder / "P02" / "broken.bin").write_bytes(b"not an EIT file")

    output = run_import(str(folder), "--user", "riccardo")

    assert Recording.objects.count() == 2
    assert "✕ P02/broken.bin: " in output
    assert str(folder.parent) not in output.split("broken.bin: ")[1]  # never a path of the app in the reason


def test_a_study_the_user_cannot_see_is_an_error(user, folder):
    Study.objects.create(name="I-RESP")

    with pytest.raises(CommandError, match="I-RESP"):
        run_import(str(folder), "--user", "riccardo", "--study", "I-RESP")


def test_a_path_that_is_not_a_folder_is_an_error(user, tmp_path):
    with pytest.raises(CommandError, match="is not a folder"):
        run_import(str(tmp_path / "missing"), "--user", "riccardo")
