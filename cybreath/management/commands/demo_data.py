"""manage.py demo_data: synthetic studies, patients and recordings, to look at the app. Never patient files.

    .venv/bin/python manage.py demo_data --user kernel236
    .venv/bin/python manage.py demo_data --delete          # only delete the demo data

Each run deletes the demo data of the previous run and creates it again; the other data is left alone.
The demo analyses have fasteit_version "demo": they were not computed, they only give the recordings a state.
"""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import models, transaction
from django.utils import timezone

from cybreath.models import Analysis, Patient, Recording, Segment, Study, StudyMembership

PEEP_STUDY = "Demo - PEEP supine and park bench"
NIV_STUDY = "Demo - NIV interfaces"
UNASSIGNED_FILES = ["demo_unassigned.bin", "demo_unassigned.eit"]

# The ventilator signals as fastEIT names them.
ALL_SIGNALS = ["airway_pressure", "flow", "volume"]
NO_VOLUME = ["airway_pressure"]  # no tidal volume in the file: the app will ask for it

TO_SEGMENT = Recording.Status.TO_SEGMENT
TO_REVIEW = Recording.Status.TO_REVIEW
APPROVED = Recording.Status.APPROVED

# PEEP study: patient, label (= position), state, signals in the file, heart rate typed.
PEEP_RECORDINGS = [
    ("D01", "supine", APPROVED, ALL_SIGNALS, 78),
    ("D01", "park bench", TO_REVIEW, ALL_SIGNALS, None),
    ("D02", "supine", TO_REVIEW, ALL_SIGNALS, 64),
    ("D02", "park bench", TO_SEGMENT, NO_VOLUME, 70),
    ("D03", "supine", TO_SEGMENT, ALL_SIGNALS, None),
    ("D03", "park bench", TO_SEGMENT, ALL_SIGNALS, None),
    ("D04", "supine", APPROVED, ALL_SIGNALS, 85),
    ("D04", "park bench", TO_REVIEW, ALL_SIGNALS, 82),
]

# NIV study: patient, interface; one tidal recording each, all approved.
NIV_RECORDINGS = [("N01", "helmet"), ("N02", "face mask"), ("N03", "helmet")]


class Command(BaseCommand):
    help = "Create synthetic demo studies, patients and recordings (deleting the demo data of a previous run)."

    def add_arguments(self, parser):
        parser.add_argument("--user", help="the user who uploads the recordings and leads the studies")
        parser.add_argument("--delete", action="store_true", help="only delete the demo data, create nothing")

    def handle(self, *args, **options):
        if options["delete"]:
            with transaction.atomic():
                delete_demo_data()
            self.stdout.write(self.style.SUCCESS("Demo data deleted; the other data is left alone."))
            return
        if not options["user"]:
            raise CommandError("Give --user USERNAME to create the demo data, or --delete to delete it.")

        User = get_user_model()
        try:
            user = User.objects.get(username=options["user"])
        except User.DoesNotExist:
            raise CommandError(
                f'No user "{options["user"]}": create it first (createsuperuser or the admin).'
            ) from None

        with transaction.atomic():  # all or nothing: an error leaves the database as it was
            delete_demo_data()
            create_demo_data(user)

        n_patients = Patient.objects.filter(study__name__in=[PEEP_STUDY, NIV_STUDY]).count()
        n_recordings = demo_recordings().count()
        message = f"Demo data for {user.username}: 2 studies, {n_patients} patients, {n_recordings} recordings."
        self.stdout.write(self.style.SUCCESS(message))


def demo_recordings():
    return Recording.objects.filter(
        models.Q(study__name__in=[PEEP_STUDY, NIV_STUDY]) | models.Q(study=None, filename__in=UNASSIGNED_FILES)
    )


def delete_demo_data():
    """Delete the demo data, children first: PROTECT refuses a study that still has patients or recordings."""
    demo_recordings().delete()  # their segments and analyses go with them (CASCADE)
    Patient.objects.filter(study__name__in=[PEEP_STUDY, NIV_STUDY]).delete()
    Study.objects.filter(name__in=[PEEP_STUDY, NIV_STUDY]).delete()  # the memberships go with them


def create_demo_data(user):
    peep_study = Study.objects.create(
        name=PEEP_STUDY,
        description="Synthetic data: PEEP trials, supine and in park bench position.",
        analysis_settings={"peep_levels": [16, 14, 12, 10, 8, 6, 4, 2, 0]},
    )
    for code, label, status, signals, heart_rate in PEEP_RECORDINGS:
        patient, _ = Patient.objects.get_or_create(study=peep_study, code=code)
        recording = make_recording(
            user,
            peep_study,
            patient,
            filename=f"{code}_{label.replace(' ', '_')}.bin",
            label=label,
            position=label,
            duration=1500,
            signals=signals,
            heart_rate_bpm=heart_rate,
            status=status,
        )
        if status != TO_SEGMENT:
            add_phase(recording, 0, 120, "tidal", "baseline")
            add_phase(recording, 130, 1450, "peep_trial", "trial")
            add_analysis(recording, user)

    niv_study = Study.objects.create(name=NIV_STUDY, description="Synthetic data: tidal breathing with two interfaces.")
    for code, interface in NIV_RECORDINGS:
        patient = Patient.objects.create(study=niv_study, code=code)
        recording = make_recording(
            user,
            niv_study,
            patient,
            filename=f"{code}_T0.bin",
            label="T0",
            interface=interface,
            duration=600,
            signals=ALL_SIGNALS,
            heart_rate_bpm=72,
            status=APPROVED,
        )
        add_phase(recording, 0, 600, "tidal", "tidal")
        add_analysis(recording, user)

    for study in (peep_study, niv_study):
        StudyMembership.objects.create(study=study, user=user, role=StudyMembership.Role.LEAD)

    # Two files not assigned to a study: a .bin and a .eit, which cannot be analysed (no reconstructed images).
    make_recording(user, None, None, filename=UNASSIGNED_FILES[0], duration=300, signals=ALL_SIGNALS)
    make_recording(
        user, None, None, filename=UNASSIGNED_FILES[1], duration=300, signals=[], file_format="eit", analysable=False
    )


def make_recording(user, study, patient, *, filename, duration, signals, file_format="bin", analysable=True, **info):
    # What fastEIT would read from the header of a Dräger file recorded at 50 Hz.
    return Recording.objects.create(
        study=study,
        patient=patient,
        uploaded_by=user,
        filename=filename,
        vendor="draeger",
        file_format=file_format,
        analysable=analysable,
        fs=50.0,
        n_frames=int(duration * 50),
        duration=duration,
        signals=signals,
        **info,
    )


def add_phase(recording, start, end, label, phase_name):
    Segment.objects.create(
        recording=recording,
        category=Segment.Category.PHASE,
        start=start,
        end=end,
        label=label,
        phase_name=phase_name,
    )


def add_analysis(recording, user):
    approved = recording.status == APPROVED
    now = timezone.now()
    Analysis.objects.create(
        recording=recording,
        fasteit_version="demo",  # not computed by fastEIT: it only gives the recording its state
        settings_used=recording.study.analysis_settings,
        processed_at=now,
        approved_by=user if approved else None,
        approved_at=now if approved else None,
    )
