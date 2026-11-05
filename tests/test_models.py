"""The rules that the models and the database enforce."""

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError

from studies.models import Patient, Study, StudyMembership

# Every test here reads or writes the database.
pytestmark = pytest.mark.django_db


@pytest.fixture
def user():
    return get_user_model().objects.create_user(username="riccardo", password="test-password")


@pytest.fixture
def study():
    return Study.objects.create(name="SPARK")


def test_a_person_is_once_in_a_study(user, study):
    StudyMembership.objects.create(study=study, user=user)

    with pytest.raises(IntegrityError):
        StudyMembership.objects.create(study=study, user=user, role=StudyMembership.Role.LEAD)


def test_the_studies_of_a_user_go_through_the_membership(user, study):
    StudyMembership.objects.create(study=study, user=user, role=StudyMembership.Role.LEAD)

    assert list(user.studies.all()) == [study]


def test_a_patient_code_is_once_in_a_study(study):
    Patient.objects.create(study=study, code="P01")

    with pytest.raises(IntegrityError):
        Patient.objects.create(study=study, code="P01")


def test_the_same_code_can_be_in_two_studies(study):
    other_study = Study.objects.create(name="Other study")
    Patient.objects.create(study=study, code="P01")
    Patient.objects.create(study=other_study, code="P01")

    assert Patient.objects.filter(code="P01").count() == 2
