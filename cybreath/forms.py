"""The forms of the app: Django checks what the browser sends before a view uses it."""

from itertools import pairwise
from pathlib import Path

from django import forms
from django.contrib.auth.forms import AuthenticationForm

from .models import Analysis, Patient, Recording, Segment, Study

# The files fastEIT can open: Dräger .bin (and .eit, kept but not analysable), Timpel .csv, .txt and .asc.
EIT_EXTENSIONS = {".bin", ".eit", ".csv", ".txt", ".asc"}

# The information that changes the analysis: changed on a processed recording, it brings it back to "To review".
ANALYSIS_FIELDS = {"study", "patient", "label", "position", "interface", "tidal_volume_ml", "heart_rate_bpm"}

# The types of phase, as fastEIT names them (the label of a phase), and as the pages show them.
PHASE_TYPES = {"tidal": "tidal", "peep_trial": "PEEP trial"}
# The segments drawn on the Segment page. The PEEP steps are placed later, on the breaths found by Process.
DRAWN_CATEGORIES = (Segment.Category.PHASE, Segment.Category.EXCLUSION)


class UploadForm(forms.Form):
    """One uploaded file and where it goes: a study of the user, or the unassigned files."""

    file = forms.FileField()
    study = forms.ModelChoiceField(queryset=Study.objects.none(), required=False)  # empty = unassigned

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        # Only the studies the user can see: the id of another study is refused as "not a valid choice".
        self.fields["study"].queryset = Study.objects.visible_to(user)

    def clean_file(self):
        uploaded = self.cleaned_data["file"]
        if Path(uploaded.name).suffix.lower() not in EIT_EXTENSIONS:
            raise forms.ValidationError("Not an EIT file: fastEIT reads .bin, .eit, .csv, .txt and .asc files.")
        return uploaded


class LoginForm(AuthenticationForm):
    """The login form of Django, with "Username" and not "Username:"."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("label_suffix", "")
        super().__init__(*args, **kwargs)


class RecordingForm(forms.ModelForm):
    """The information of a recording that the user types: Django builds the fields from the model."""

    new_patient = forms.CharField(
        max_length=50,
        required=False,
        label="Or a new patient code",
        help_text="Pseudonymised, e.g. P01. It is added to the study of the recording.",
    )

    class Meta:
        model = Recording
        fields = [
            "filename",
            "study",
            "patient",
            "label",
            "position",
            "interface",
            "tidal_volume_ml",
            "heart_rate_bpm",
            "notes",
        ]
        labels = {
            "filename": "File name shown",
            "tidal_volume_ml": "Tidal volume (mL)",
            "heart_rate_bpm": "Heart rate (beats/min)",
        }
        help_texts = {
            "label": "The time point of the patient, e.g. T0. Typed by you, never taken from the file name.",
            "tidal_volume_ml": "Only if the file has no tidal volume: if typed, fastEIT uses it instead.",
            "notes": "No names or other personal data.",
        }

    # The new code right under the list of the patients, not at the end of the form.
    field_order = ["filename", "study", "patient", "new_patient"]

    def __init__(self, *args, user, can_move, **kwargs):
        kwargs.setdefault("label_suffix", "")  # "Label", not "Label:"
        super().__init__(*args, **kwargs)
        visible = Study.objects.visible_to(user)
        study_field = self.fields["study"]
        study_field.queryset = visible
        study_field.empty_label = "Unassigned files"
        if not can_move:
            # Moving a recording takes it out of its study, like deleting it: the same people can do it.
            # A disabled field ignores what the browser sends for it, even if someone forces a value.
            study_field.disabled = True
            study_field.help_text = "Only the person who uploaded it, the study lead and the administrator can move it."
        self.fields["patient"].queryset = Patient.objects.filter(study__in=visible).select_related("study")
        self.fields["patient"].label_from_instance = lambda patient: f"{patient.study.name}: {patient.code}"

    def clean(self):
        cleaned = super().clean()
        code = cleaned.get("new_patient")  # a CharField already strips the spaces
        if code and cleaned.get("study") is None:
            self.add_error("new_patient", "Assign the recording to a study first: a patient belongs to a study.")
        elif code and cleaned.get("patient") is not None:
            self.add_error("new_patient", "Choose a patient or type a new code, not both.")
        return cleaned

    def save(self, commit=True):
        recording = self.instance
        code = self.cleaned_data["new_patient"]
        if code:
            # An existing code of the study is reused: the same patient is never written twice.
            recording.patient, _ = Patient.objects.get_or_create(study=recording.study, code=code)
        processed = recording.status in (Recording.Status.TO_REVIEW, Recording.Status.APPROVED)
        if processed and (ANALYSIS_FIELDS.intersection(self.changed_data) or code):
            recording.status = Recording.Status.TO_REVIEW
            Analysis.objects.filter(recording=recording).update(approved_by=None, approved_at=None)
        return super().save(commit)


def clock(seconds):
    """A time of the file as the pages write it: 90 -> "01:30.0"."""
    minutes, rest = divmod(seconds, 60)
    return f"{int(minutes):02d}:{rest:04.1f}"


class SegmentForm(forms.ModelForm):
    """One phase or exclusion sent by the Segment page. No HTML: the form checks data that comes from the browser.

    For a phase, label is its type (tidal or peep_trial) and phase_name its name in the export; for an exclusion,
    label is its name (e.g. "cough").
    """

    class Meta:
        model = Segment
        fields = ["category", "label", "phase_name", "start", "end"]

    def __init__(self, *args, duration, **kwargs):
        super().__init__(*args, **kwargs)
        self.duration = duration  # of the file, in seconds

    def clean(self):
        cleaned = super().clean()
        category, start, end = cleaned.get("category"), cleaned.get("start"), cleaned.get("end")
        if category and category not in DRAWN_CATEGORIES:
            raise forms.ValidationError("only phases and exclusions are drawn here.")
        if category == Segment.Category.PHASE and cleaned.get("label") not in PHASE_TYPES:
            raise forms.ValidationError("a phase is tidal or PEEP trial.")
        if start is not None and end is not None:
            if start < 0:
                raise forms.ValidationError("a segment must start within the file.")
            if end > self.duration:
                raise forms.ValidationError(f"a segment must end within the file ({clock(self.duration)}).")
            if end <= start:
                raise forms.ValidationError("a segment must end after it starts.")
        return cleaned


def overlapping_phases(segments):
    """Phases that overlap, which fastEIT would analyse twice: a message for each. Touching phases do not overlap.

    Args:
        segments: Segment objects, saved or not.
    """
    phases = sorted((s for s in segments if s.category == Segment.Category.PHASE), key=lambda s: s.start)
    return [
        f"The phases at {clock(first.start)} and {clock(second.start)} overlap."
        for first, second in pairwise(phases)
        if second.start < first.end
    ]
