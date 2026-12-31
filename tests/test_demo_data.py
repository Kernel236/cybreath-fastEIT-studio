"""manage.py demo_data: it creates the demo data, rebuilds it on each run and leaves the real data alone."""

import io

import pytest
from django.core.management import CommandError, call_command

from cybreath.models import Analysis, Patient, Recording, Study

pytestmark = pytest.mark.django_db


def run_demo_data(username="riccardo"):
    call_command("demo_data", "--user", username, stdout=io.StringIO())


def test_it_creates_two_studies_led_by_the_user(user):
    run_demo_data()

    assert sorted(study.name for study in user.studies.all()) == [
        "Demo - NIV interfaces",
        "Demo - PEEP supine and park bench",
    ]
    assert Patient.objects.count() == 7
    assert Recording.objects.count() == 13  # 8 PEEP, 3 NIV, 2 unassigned


def test_the_demo_analyses_are_marked_as_not_computed(user):
    run_demo_data()

    assert set(Analysis.objects.values_list("fasteit_version", flat=True)) == {"demo"}


def test_running_it_again_rebuilds_the_same_data(user):
    run_demo_data()
    run_demo_data()

    assert Study.objects.count() == 2
    assert Recording.objects.count() == 13


def test_it_leaves_the_real_data_alone(user, study, make_recording):
    make_recording(user, study=study)

    run_demo_data()
    run_demo_data()

    assert Recording.objects.filter(study=study).count() == 1


def test_an_unknown_user_is_an_error():
    with pytest.raises(CommandError):
        run_demo_data("nobody")


def test_delete_removes_only_the_demo_data(user, study, make_recording):
    make_recording(user, study=study)
    run_demo_data()

    call_command("demo_data", "--delete", stdout=io.StringIO())

    assert list(Study.objects.values_list("name", flat=True)) == ["SPARK"]
    assert Recording.objects.count() == 1


def test_without_user_or_delete_it_says_what_to_give():
    with pytest.raises(CommandError, match="--user"):
        call_command("demo_data", stdout=io.StringIO())
