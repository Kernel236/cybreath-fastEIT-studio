"""The tables of the app (lesson 2)."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class Study(models.Model):
    """A group of recordings, with its members and its default analysis settings."""

    name = models.CharField(max_length=200, unique=True)
    description = models.TextField(blank=True)
    # Default analysis settings, with the names of the fastEIT config fields,
    # e.g. {"peep_levels": [16, 14, 12, 10, 8, 6, 4, 2, 0]}.
    analysis_settings = models.JSONField(default=dict, blank=True)
    members = models.ManyToManyField(settings.AUTH_USER_MODEL, through="StudyMembership", related_name="studies")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "studies"
        ordering = ["name"]

    def __str__(self):
        return self.name


class StudyMembership(models.Model):
    """A person in a study, with their role."""

    class Role(models.TextChoices):
        LEAD = "lead", "Study lead"
        MEMBER = "member", "Member"

    study = models.ForeignKey(Study, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField(max_length=10, choices=Role, default=Role.MEMBER)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["study", "user"], name="one_membership_per_study_and_user"),
        ]

    def __str__(self):
        return f"{self.user} in {self.study} ({self.get_role_display()})"


class Patient(models.Model):
    """A patient of a study, known only by a pseudonymised code."""

    # PROTECT: a study with patients cannot be deleted by mistake.
    study = models.ForeignKey(Study, on_delete=models.PROTECT, related_name="patients")
    code = models.CharField(max_length=50)

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(fields=["study", "code"], name="one_code_per_study"),
        ]

    def __str__(self):
        return self.code


class Recording(models.Model):
    """One recording file: what fastEIT read from it, and the information typed by the user."""

    class Status(models.TextChoices):
        TO_SEGMENT = "to_segment", "To segment"
        PROCESSING = "processing", "Processing"
        TO_REVIEW = "to_review", "To review"
        APPROVED = "approved", "Approved"

    # The file. Empty study = "Unassigned files". The path to the file arrives in lesson 6.
    study = models.ForeignKey(Study, on_delete=models.PROTECT, null=True, blank=True, related_name="recordings")
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="uploaded_recordings"
    )
    filename = models.CharField(max_length=255)  # the name shown in the app, can be renamed
    created_at = models.DateTimeField(auto_now_add=True)

    # What is in the file, read by fastEIT (load_data) when the file is imported.
    vendor = models.CharField(max_length=50)  # e.g. "draeger", "timpel"
    file_format = models.CharField(max_length=20)  # e.g. "bin", "eit", "asc", "csv"
    analysable = models.BooleanField()  # True if the file has reconstructed images
    fs = models.FloatField()  # sampling frequency, Hz
    n_frames = models.PositiveIntegerField()
    duration = models.FloatField()  # seconds
    signals = models.JSONField(default=list, blank=True)  # the signals with data, e.g. ["pressure", "flow"]

    # Information typed by the user, all optional (fastEIT RecordingContext and the heart rate).
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, null=True, blank=True, related_name="recordings")
    label = models.CharField(max_length=100, blank=True)  # e.g. "T0"
    protocol = models.CharField(max_length=100, blank=True)  # e.g. "peep_trial_supine"
    position = models.CharField(max_length=100, blank=True)
    interface = models.CharField(max_length=100, blank=True)
    tidal_volume_ml = models.FloatField(null=True, blank=True)  # asked only if the file has no tidal volume
    heart_rate_bpm = models.FloatField(null=True, blank=True)
    notes = models.TextField(blank=True)

    # Settings and state.
    analysis_settings = models.JSONField(default=dict, blank=True)  # only what differs from the study
    status = models.CharField(max_length=20, choices=Status, default=Status.TO_SEGMENT)

    def __str__(self):
        return self.filename

    def clean(self):
        # Run by forms and the admin (full_clean), not by save().
        if self.patient is not None and self.patient.study_id != self.study_id:
            raise ValidationError({"patient": "The patient belongs to another study."})


class Segment(models.Model):
    """A part of a recording: a phase, an exclusion or a PEEP step. One row = one fasteit.models.Segment."""

    class Category(models.TextChoices):
        PHASE = "phase", "Phase"
        EXCLUSION = "exclusion", "Exclusion"
        PEEP_STEP = "peep_step", "PEEP step"

    recording = models.ForeignKey(Recording, on_delete=models.CASCADE, related_name="segments")
    category = models.CharField(max_length=20, choices=Category)
    start = models.FloatField()  # seconds from the start of the file
    end = models.FloatField()  # seconds from the start of the file
    label = models.CharField(max_length=50, blank=True)  # for a phase: "tidal" or "peep_trial"
    phase_name = models.CharField(max_length=50, blank=True)  # for a phase: its name in the export, e.g. "baseline"
    source = models.CharField(max_length=20, default="manual")
    # A PEEP step placed by hand: peep, plateau, driving_pressure, tidal_volume.
    # The peep_trial phase: tidal_volumes, the tidal volume of each step found by fastEIT, in time order.
    parameters = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["start"]
        constraints = [
            models.CheckConstraint(condition=models.Q(end__gt=models.F("start")), name="segment_ends_after_start"),
        ]

    def __str__(self):
        return f"{self.get_category_display()} {self.start:g}-{self.end:g} s"
