"""The tables of the app (lesson 2)."""

import uuid
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone

# An analysis without approval: who, when, and the version of fastEIT it was given on (Analysis.update(**NO_APPROVAL)).
NO_APPROVAL = {"approved_by": None, "approved_at": None, "approved_version": ""}


def unsafe_cell(value):
    """What is wrong with a text as a cell of the exported CSV (a patient code, a label, the name of a phase), or "".

    A spreadsheet (Excel, LibreOffice) reads a cell that starts with = + - or @ as a formula, and could compute it, or
    open a link, when the file is opened; and Excel in some languages (Italian) splits the cells of a CSV at ";", so a
    text with one could start a new cell that is a formula.
    """
    if value.startswith(("=", "+", "-", "@")):
        return "cannot start with = + - or @: a spreadsheet would read it as a formula"
    if any(character in value for character in ";\t\r\n"):
        return "cannot contain ; or a tab or a new line: a spreadsheet could split the cell there"
    return ""


def not_a_formula(value):
    """The validator of those texts, in the forms and the admin: never a formula in a cell of the export."""
    if problem := unsafe_cell(value):
        raise ValidationError(f"It {problem}.")


def recording_path(recording, filename):
    """Where an uploaded file is saved, inside MEDIA_ROOT: a generated name, so no patient name reaches the disk."""
    return f"recordings/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"


class StudyQuerySet(models.QuerySet):
    def visible_to(self, user):
        """The studies a user can see: every study for an administrator, otherwise the ones they are a member of."""
        if not user.is_authenticated:
            return self.none()
        if user.is_superuser:
            return self
        return self.filter(members=user)


class Study(models.Model):
    """A group of recordings, with its members and its default analysis settings."""

    name = models.CharField(max_length=200, unique=True)
    description = models.TextField(blank=True)
    # Default analysis settings, with the names of the fastEIT config fields,
    # e.g. {"peep_levels": [16, 14, 12, 10, 8, 6, 4, 2, 0], "ri_levels": [14, 4]}: the levels of the protocol, and
    # the two between which fastEIT computes the R/I (without them, no R/I).
    analysis_settings = models.JSONField(default=dict, blank=True)
    members = models.ManyToManyField(settings.AUTH_USER_MODEL, through="StudyMembership", related_name="studies")
    created_at = models.DateTimeField(auto_now_add=True)

    objects = StudyQuerySet.as_manager()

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
    code = models.CharField(max_length=50, validators=[not_a_formula])

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(fields=["study", "code"], name="one_code_per_study"),
        ]

    def __str__(self):
        return self.code


class RecordingQuerySet(models.QuerySet):
    def visible_to(self, user):
        """The recordings a user can see: those of their studies, and the unassigned files they uploaded.

        Every page starts from here, never from Recording.objects.get(pk=...): a user who types the id of a
        recording of another study in the address bar gets "not found".
        """
        if not user.is_authenticated:
            return self.none()
        if user.is_superuser:
            return self
        return self.filter(models.Q(study__members=user) | models.Q(study__isnull=True, uploaded_by=user))

    def deletable_by(self, user):
        """The recordings a user can delete, or move to another study: those they uploaded and those of the studies
        they lead; every one for the administrator. Deleting takes the segments and the results with it."""
        if not user.is_authenticated:
            return self.none()
        if user.is_superuser:
            return self
        lead = StudyMembership.Role.LEAD
        # One filter() for both conditions: the same membership is the user's and is a lead.
        led = models.Q(study__memberships__user=user, study__memberships__role=lead)
        return self.filter(models.Q(uploaded_by=user) | led).distinct()


class Recording(models.Model):
    """One recording file: what fastEIT read from it, and the information typed by the user."""

    class Status(models.TextChoices):
        TO_SEGMENT = "to_segment", "To segment"
        TO_PROCESS = "to_process", "To process"  # segmented and saved: waits for Process
        PROCESSING = "processing", "Processing"
        TO_REVIEW = "to_review", "To review"
        APPROVED = "approved", "Approved"

    # The file. Empty study = "Unassigned files".
    study = models.ForeignKey(Study, on_delete=models.PROTECT, null=True, blank=True, related_name="recordings")
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="uploaded_recordings"
    )
    file = models.FileField(upload_to=recording_path, blank=True)  # the original file; empty only for demo data
    sha256 = models.CharField(max_length=64, blank=True, db_index=True)  # fingerprint of the content, for duplicates
    filename = models.CharField(max_length=255)  # imported as it is; the user can rename it in the app
    created_at = models.DateTimeField(auto_now_add=True)

    # What is in the file, read by fastEIT (load_data) when the file is imported.
    vendor = models.CharField(max_length=50)  # e.g. "draeger", "timpel"
    file_format = models.CharField(max_length=20)  # e.g. "bin", "eit", "asc", "csv"
    analysable = models.BooleanField()  # True if the file has reconstructed images
    fs = models.FloatField()  # sampling frequency, Hz
    n_frames = models.PositiveIntegerField()
    duration = models.FloatField()  # seconds
    signals = models.JSONField(default=list, blank=True)  # as fastEIT names them, e.g. ["airway_pressure", "flow"]

    # Information typed by the user, all optional (fastEIT RecordingContext and the heart rate).
    # Nothing is deduced from the file name, which can be wrong. Tidal or PEEP trial is the label of each phase.
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, null=True, blank=True, related_name="recordings")
    label = models.CharField(max_length=100, blank=True, validators=[not_a_formula])  # e.g. "T0"
    position = models.CharField(max_length=100, blank=True)
    interface = models.CharField(max_length=100, blank=True)
    tidal_volume_ml = models.FloatField(null=True, blank=True)  # asked only if the file has no tidal volume
    heart_rate_bpm = models.FloatField(null=True, blank=True)
    notes = models.TextField(blank=True)

    # State. The method of fastEIT is the same for every recording: no settings of its own (decision of 2026-11-07).
    status = models.CharField(max_length=20, choices=Status, default=Status.TO_SEGMENT)
    processing_started_at = models.DateTimeField(null=True, blank=True)  # while Processing: the time in the bar
    # The worker began the work (processing.run); False: claimed, it waits in the queue. Only the worker writes True:
    # a click on Process is never a sign that the worker is alive.
    processing_begun = models.BooleanField(default=False)
    process_error = models.TextField(blank=True)  # why the last Process failed, shown on the page

    # A work begun this long ago and not ended is taken for dead (it hung, or the worker died on it); a work waiting
    # in the queue, only after this long without a sign of the worker (worker_seen_since). Then it can start again.
    STALE_AFTER = timedelta(minutes=30)

    objects = RecordingQuerySet.as_manager()

    def __str__(self):
        return self.filename

    def clean(self):
        # Run by forms and the admin (full_clean), not by save().
        if self.patient is not None and self.patient.study_id != self.study_id:
            raise ValidationError({"patient": "The patient belongs to another study."})

    def information_changed(self):
        """An information fastEIT uses changed (study, patient, label, tidal volume, heart rate...): the analysis and
        its tables have the old ones, so they are no longer the results of this recording. A processed recording waits
        for Process again ("To process"), its approval withdrawn; during a run too: without its claim the run saves
        nothing. The caller saves the recording.
        """
        processed = (Recording.Status.TO_REVIEW, Recording.Status.APPROVED, Recording.Status.PROCESSING)
        if self.status in processed:
            self.status = Recording.Status.TO_PROCESS
            self.processing_started_at = None
        # An approval goes in any state: a Rerun that failed can leave one on a recording "To process".
        Analysis.objects.filter(recording=self).update(**NO_APPROVAL)

    def move_to(self, study):
        """Move the recording to another study (None: the unassigned files) and save it. The patient code follows it:
        the same code in the new study (a patient belongs to a study); the study is information fastEIT uses (its PEEP
        levels), so a processed recording goes back to "To process". To the study it is in: nothing changes."""
        if (study.pk if study else None) == self.study_id:
            return
        code = self.patient.code if self.patient else ""
        self.study = study
        self.patient = Patient.objects.get_or_create(study=study, code=code)[0] if study and code else None
        self.information_changed()
        self.save()

    def withdraw_approval(self):
        """Withdraw the approval (the button on the Results page): an approved recording is to review again. The
        caller saves the recording."""
        if self.status == Recording.Status.APPROVED:
            self.status = Recording.Status.TO_REVIEW
            Analysis.objects.filter(recording=self).update(**NO_APPROVAL)

    def open_for_rerun(self):
        """An approved recording sent to Process again (the ticked recordings of the table): "To review", so that
        Process can take it. Its approval stays on the analysis until the run ends: processing.run keeps it if the
        results are identical, and drops it if not. Withdraw (the Results page) is another thing: it drops it at once.

        One conditional UPDATE: only if it is still approved in the database (a colleague may have changed its
        information since this request read it), and only the state: what someone changed meanwhile stays.

        Returns:
            True if it was opened.
        """
        opened = Recording.objects.filter(pk=self.pk, status=Recording.Status.APPROVED).update(
            status=Recording.Status.TO_REVIEW
        )
        if opened:
            self.status = Recording.Status.TO_REVIEW
        return opened == 1

    def approval_problem(self):
        """Why the analysis cannot be approved, or None. Every phase must be analysed by fastEIT: a phase that is not
        would be missing from the data of the study without a trace."""
        analysis = Analysis.objects.filter(recording=self).first()
        if analysis is None:
            return "Process the recording first."
        if not analysis.review.get("phases"):
            return "The analysis has no phase: add one on the Segment page and Process again."
        phase = unfinished_phase(analysis.review.get("phases", []))
        if phase is None:
            return None
        if phase["status"] == "needs_steps":
            return (
                f'The phase "{phase["name"]}" needs its steps: place them on the Review page and Rerun, or delete '
                "the phase on the Segment page."
            )
        return (
            f'The phase "{phase["name"]}" was not analysed by fastEIT: its message is on the Review page; '
            "delete the phase on the Segment page, or change it and Process again."
        )

    def approve(self, user, processed_at):
        """The analysis is right: the recording becomes the official data of the study ("Approved"), with who and when.

        Only from "To review" (processed, with the segments and information of today), only the analysis the page
        showed (processed_at, its ticket: a Rerun from another window makes a new one), and only if fastEIT analysed
        every phase (approval_problem). One conditional UPDATE, as the claim of Process: two clicks, two windows,
        a Rerun meanwhile can never approve what nobody saw. The approval of the analysis in the same transaction.

        Returns:
            True if approved; False otherwise (nothing changed).
        """
        if self.approval_problem():
            return False
        with transaction.atomic():
            mine = Recording.objects.filter(
                pk=self.pk, status=Recording.Status.TO_REVIEW, analysis__processed_at=processed_at
            )
            approved = mine.update(status=Recording.Status.APPROVED) == 1
            if approved:
                Analysis.objects.filter(recording=self).update(
                    approved_by=user, approved_at=timezone.now(), approved_version=models.F("fasteit_version")
                )
        if approved:
            self.status = Recording.Status.APPROVED
        return approved

    def is_being_processed(self):
        """Processing and not taken for dead: a run may still be working on it, or it waits in the queue while the
        worker works on the others (see STALE_AFTER)."""
        started = self.processing_started_at
        if self.status != Recording.Status.PROCESSING or started is None:
            return False
        since = timezone.now() - self.STALE_AFTER
        if self.processing_begun:
            return started >= since  # the worker is on it (one at a time): at most STALE_AFTER
        return started >= since or Recording.worker_seen_since(since)

    @classmethod
    def worker_seen_since(cls, since):
        """Whether the worker showed it is alive since then: it began a recording, or saved an analysis (between
        two recordings of the queue). Never a claim: anyone can press Process. One worker for the whole installation:
        a long queue is never taken for dead while it moves."""
        return (
            cls.objects.filter(
                status=cls.Status.PROCESSING, processing_begun=True, processing_started_at__gte=since
            ).exists()
            or Analysis.objects.filter(processed_at__gte=since).exists()
        )

    def segments_changed(self, has_phase):
        """New segments were saved on the Segment page: an analysis, if any, no longer matches them.

        With a phase the recording waits for Process ("To process"); without any it is "To segment" again. An
        approval is withdrawn. The caller saves the recording.
        """
        self.status = Recording.Status.TO_PROCESS if has_phase else Recording.Status.TO_SEGMENT
        self.process_error = ""
        self.processing_started_at = None
        Analysis.objects.filter(recording=self).update(**NO_APPROVAL)

    @classmethod
    def claim_for_processing(cls, pk):
        """Start Process on a recording "To process", again on one "To review" (Rerun, with the same segments), or on
        a Processing taken for dead. Not on an approved one.

        One conditional UPDATE: the database changes the row only if its state is still the expected one, so of two
        clicks, two windows or two people at the same instant only one starts the work.

        Returns:
            The time of the claim, the ticket of this run (finish_processing and fail_processing need it); None if
            the recording was not claimed.
        """
        now = timezone.now()
        since = now - cls.STALE_AFTER
        ready = models.Q(status__in=[cls.Status.TO_PROCESS, cls.Status.TO_REVIEW])
        old = models.Q(status=cls.Status.PROCESSING, processing_started_at__lt=since)
        stale = old & models.Q(processing_begun=True)  # begun and hung
        if not cls.worker_seen_since(since):
            stale = old  # no sign of the worker: the ones waiting in the queue too
        changed = cls.objects.filter(ready | stale, pk=pk).update(
            status=cls.Status.PROCESSING, processing_started_at=now, processing_begun=False, process_error=""
        )
        return now if changed == 1 else None

    def _own_claim(self, claimed_at):
        """The row of this recording only while it is Processing for the run that claimed it at claimed_at.

        A run that hung and was claimed again after STALE_AFTER has an old ticket: it can no longer end anything.
        """
        return Recording.objects.filter(
            pk=self.pk, status=Recording.Status.PROCESSING, processing_started_at=claimed_at
        )

    def begin_processing(self, claimed_at):
        """The run begins (processing.run, in the worker): the claim was taken when the recording joined the queue,
        so its time becomes now, the new ticket of the run. Only if the claim is still this run's.

        Returns:
            The new ticket; None if the claim is no longer this run's (claimed again, or the segments changed).
        """
        now = timezone.now()
        begun = self._own_claim(claimed_at).update(processing_started_at=now, processing_begun=True)
        return now if begun == 1 else None

    def finish_processing(self, claimed_at, approved=False):
        """The work is done: "To review", or "Approved" when the run kept an approval (identical results); only if it
        is still this run's claim (nothing changed meanwhile)."""
        status = Recording.Status.APPROVED if approved else Recording.Status.TO_REVIEW
        return self._own_claim(claimed_at).update(status=status, processing_started_at=None) == 1

    def fail_processing(self, message, claimed_at):
        """The work failed: back to "To process", with the reason for the user (never a path of the server). An
        approval kept for a Rerun (open_for_rerun) goes too: it lives only while a run can find the same results."""
        failed = self._own_claim(claimed_at).update(
            status=Recording.Status.TO_PROCESS, processing_started_at=None, process_error=message
        )
        if failed == 1:
            Analysis.objects.filter(recording=self).update(**NO_APPROVAL)

    @property
    def reviewable(self):
        """Processed, with a file: its breaths can be reviewed (the page "Review the breaths")."""
        return bool(self.file) and self.status in (self.Status.TO_REVIEW, self.Status.APPROVED)

    def can_be_deleted_by(self, user):
        """Whether the user can delete this recording, or move it to another study (the rule: deletable_by).

        Read from the database, not from this object: a form may already have changed its study in memory.
        Any member of the study can change the rest of the information.
        """
        return Recording.objects.deletable_by(user).filter(pk=self.pk).exists()


@receiver(post_delete, sender=Recording)
def delete_the_file(sender, instance, **kwargs):
    """A deleted recording takes its file with it: Django does not delete files by itself.

    A signal and not a delete() method: it also runs when recordings are deleted in bulk (admin, demo_data).
    on_commit: the file goes only if the deletion is really saved, not if its transaction is undone.
    """
    if instance.file:
        transaction.on_commit(lambda: instance.file.delete(save=False))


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
    # For a phase: its name in the export, e.g. "baseline".
    phase_name = models.CharField(max_length=50, blank=True, validators=[not_a_formula])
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


def unfinished_phase(phases):
    """The first phase fastEIT did not finish (its status, from fastEIT, is "needs_steps" or "failed"), or None: what
    stops an approval (Recording.approval_problem, and the chip of the table)."""
    return next((phase for phase in phases if phase["status"] != "done"), None)


class Analysis(models.Model):
    """The result of "Process" for a recording: one per recording, "Rerun" replaces it."""

    recording = models.OneToOneField(Recording, on_delete=models.CASCADE, related_name="analysis")
    fasteit_version = models.CharField(max_length=50)  # e.g. "0.7.0a1"
    settings_used = models.JSONField(default=dict)  # study + recording settings, as they were used
    processed_at = models.DateTimeField()
    # PROTECT: a user who approved analyses cannot be deleted (deactivate them instead).
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="approved_analyses",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    # The version of fastEIT of the results the person approved: the version of this analysis, or an older one when
    # a Rerun gave identical results and kept the approval (processing.run). Empty before 2026-11-28.
    approved_version = models.CharField(max_length=50, blank=True, default="")
    # What the review page needs and the tables do not have: one summary per phase (state, breaths found and used,
    # shares of the regions), the signal fastEIT found the breaths on (one value per image), the tidal image and the
    # masks of the regions. Never the pixels. The breaths, steps and log are read from the tables.
    review = models.JSONField(default=dict, blank=True)

    class Meta:
        verbose_name_plural = "analyses"
        constraints = [
            # An approval always has both who and when, or neither.
            models.CheckConstraint(
                condition=models.Q(approved_by__isnull=True, approved_at__isnull=True)
                | models.Q(approved_by__isnull=False, approved_at__isnull=False),
                name="approved_with_who_and_when",
            ),
        ]

    def __str__(self):
        return f"Analysis of {self.recording}"


class ResultTable(models.Model):
    """One table of the results of one phase, as CSV, exactly as fastEIT's write_csv writes it."""

    analysis = models.ForeignKey(Analysis, on_delete=models.CASCADE, related_name="tables")
    phase = models.CharField(max_length=50, blank=True)  # the phase name in the export, e.g. "baseline"
    name = models.CharField(max_length=50)  # recordings, breaths, steps, settings or log
    content = models.TextField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["analysis", "phase", "name"], name="one_table_per_phase_and_name"),
        ]

    def __str__(self):
        return f"{self.phase} {self.name}".strip()


class BackupRun(models.Model):
    """One backup of the installation (lesson 13): when, which archive of the database, how many new recordings, how
    it went. The app warns when the last good one is too old (backup.warning). The backups themselves are in the folder
    of the backups, never in the database."""

    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True, blank=True)
    ok = models.BooleanField(default=False)
    file = models.CharField(max_length=100, blank=True)  # the archive of the database, in database/
    size = models.BigIntegerField(null=True, blank=True)  # of that archive, in bytes
    files_added = models.PositiveIntegerField(default=0)  # recordings copied for the first time, into files/
    message = models.TextField(blank=True)  # why it failed

    class Meta:
        ordering = ["-started_at"]  # the last one first

    def __str__(self):
        return self.file or f"Failed backup of {self.started_at:%Y-%m-%d %H:%M}"
