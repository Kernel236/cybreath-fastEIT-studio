"""Who sees what: each person sees only their studies; the administrator sees everything."""

import pytest
from django.contrib.auth.models import AnonymousUser

from cybreath.models import Recording, Study, StudyMembership

pytestmark = pytest.mark.django_db


@pytest.fixture
def other_user(django_user_model):
    return django_user_model.objects.create_user(username="other", password="test-password")


def test_a_member_sees_only_their_studies(user, study):
    StudyMembership.objects.create(study=study, user=user)
    Study.objects.create(name="Other study")

    assert list(Study.objects.visible_to(user)) == [study]


def test_the_administrator_sees_every_study(admin_user, study):
    Study.objects.create(name="Other study")

    assert Study.objects.visible_to(admin_user).count() == 2


def test_a_member_sees_the_recordings_of_their_studies(user, other_user, study, make_recording):
    StudyMembership.objects.create(study=study, user=user)
    in_my_study = make_recording(other_user, study=study)  # uploaded by a colleague: still visible
    make_recording(other_user, study=Study.objects.create(name="Other study"))

    assert list(Recording.objects.visible_to(user)) == [in_my_study]


def test_unassigned_files_are_seen_only_by_who_uploaded_them(user, other_user, make_recording):
    mine = make_recording(user, filename="mine.bin")
    make_recording(other_user, filename="theirs.bin")

    assert list(Recording.objects.visible_to(user)) == [mine]


def test_a_recording_is_listed_once_even_with_many_members(user, other_user, study, make_recording):
    StudyMembership.objects.create(study=study, user=user)
    StudyMembership.objects.create(study=study, user=other_user)
    make_recording(user, study=study)

    assert Recording.objects.visible_to(user).count() == 1


def test_the_administrator_sees_every_recording(admin_user, user, other_user, make_recording):
    make_recording(user)
    make_recording(other_user)

    assert Recording.objects.visible_to(admin_user).count() == 2


def test_a_visitor_who_is_not_logged_in_sees_nothing(user, study, make_recording):
    make_recording(user, study=study)

    assert not Study.objects.visible_to(AnonymousUser()).exists()
    assert not Recording.objects.visible_to(AnonymousUser()).exists()
