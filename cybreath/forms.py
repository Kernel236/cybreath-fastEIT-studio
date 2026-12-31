"""The forms of the app: Django checks what the browser sends before a view uses it."""

from collections import Counter
from itertools import pairwise
from pathlib import Path

from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .first_run import code_matches
from .models import Patient, Recording, Segment, Study, not_a_formula

# The files fastEIT can open: Dräger .bin (and .eit, kept but not analysable), Timpel .csv, .txt and .asc.
EIT_EXTENSIONS = {".bin", ".eit", ".csv", ".txt", ".asc"}

# The information that changes the analysis: changed on a processed recording, it brings it back to "To process".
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
        validators=[not_a_formula],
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

    def __init__(self, *args, user, can_move, with_notes=True, **kwargs):
        kwargs.setdefault("label_suffix", "")  # "Label", not "Label:"
        super().__init__(*args, **kwargs)
        if not with_notes:
            # The Segment page writes the notes in its header: its Information tab leaves them as they are (a field
            # missing from the form is not saved; with it, a Save would write back the notes the page was opened with).
            del self.fields["notes"]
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
        if ANALYSIS_FIELDS.intersection(self.changed_data) or code:
            recording.information_changed()
        return super().save(commit)


class RowInfoForm(forms.Form):
    """Patient and label of a recording, changed in its row of the table (lesson 7), with the rules of RecordingForm:
    a code is added to the study of the recording, a recording without study has no patient, and a change of what
    fastEIT uses sends a processed recording back to "To process"."""

    patient = forms.CharField(max_length=50, required=False, validators=[not_a_formula])  # the code; empty: none
    label = forms.CharField(max_length=100, required=False, validators=[not_a_formula])

    def __init__(self, *args, recording, **kwargs):
        super().__init__(*args, **kwargs)
        self.recording = recording

    def clean_patient(self):
        code = self.cleaned_data["patient"]
        if code and self.recording.study is None:
            raise forms.ValidationError("Assign the recording to a study first: a patient belongs to a study.")
        return code

    def save(self):
        recording = self.recording
        code, label = self.cleaned_data["patient"], self.cleaned_data["label"]
        patient = Patient.objects.get_or_create(study=recording.study, code=code)[0] if code else None
        if patient != recording.patient or label != recording.label:
            recording.patient, recording.label = patient, label
            recording.information_changed()
            recording.save()
        return recording


class TidalVolumeForm(forms.Form):
    """The tidal volume of a recording whose file has none, typed from the yellow badge of its row. Information
    fastEIT uses: a processed recording goes back to "To process"."""

    tidal_volume_ml = forms.FloatField(min_value=1, max_value=5000)  # mL; only stops typing errors

    def __init__(self, *args, recording, **kwargs):
        super().__init__(*args, **kwargs)
        self.recording = recording

    def save(self):
        recording = self.recording
        if self.cleaned_data["tidal_volume_ml"] != recording.tidal_volume_ml:
            recording.tidal_volume_ml = self.cleaned_data["tidal_volume_ml"]
            recording.information_changed()
            recording.save()
        return recording


class FirstRunForm(UserCreationForm):
    """The administrator of a new installation: the setup code printed when the server started, then the name and the
    password (with the rules of AUTH_PASSWORD_VALIDATORS, as for every account)."""

    code = forms.CharField(
        label="Setup code",
        help_text="Shown when the server started (deploy/start.sh prints it; or: docker compose logs app).",
    )
    field_order = ["code", "username", "password1", "password2"]

    def clean_code(self):
        code = self.cleaned_data["code"]
        if not code_matches(code):
            raise forms.ValidationError(
                "This is not the setup code. It is in the log of the server: restart it (deploy/start.sh) for a new "
                "one."
            )
        return code

    def save(self, commit=True):
        user = super().save(commit=False)
        user.is_staff = user.is_superuser = True  # the administrator: the admin pages, every study
        if commit:
            user.save()
        return user


def clock(seconds):
    """A time of the file as the pages write it: 90 -> "01:30.0".

    Rounded to a tenth first, then split: 119.96 is "02:00.0", not "01:60.0" (as formatTime in segment_rules.js).
    """
    minutes, tenths = divmod(round(seconds * 10), 600)
    return f"{minutes:02d}:{tenths / 10:04.1f}"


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
        check_span(start, end, self.duration)
        return cleaned


def check_span(start, end, duration):
    """A segment starts and ends within the file, the end after the start (when both are numbers)."""
    if start is None or end is None:
        return
    if start < 0:
        raise forms.ValidationError("a segment must start within the file.")
    if end > duration:
        raise forms.ValidationError(f"a segment must end within the file ({clock(duration)}).")
    if end <= start:
        raise forms.ValidationError("a segment must end after it starts.")


class StepForm(forms.Form):
    """One PEEP step placed by hand on the review page, as fastEIT wants it: where it is and its PEEP; plateau, driving
    pressure and tidal volume only if known (from the ventilator or the case report form). No HTML: it checks data
    that comes from the browser. The limits only stop typing errors."""

    start = forms.FloatField()
    end = forms.FloatField()
    peep = forms.FloatField(min_value=0, max_value=50)  # cmH2O
    plateau = forms.FloatField(required=False, min_value=0, max_value=100)  # cmH2O
    driving_pressure = forms.FloatField(required=False, min_value=0, max_value=100)  # cmH2O
    tidal_volume = forms.FloatField(required=False, min_value=0, max_value=5000)  # mL

    def __init__(self, *args, duration, **kwargs):
        super().__init__(*args, **kwargs)
        self.duration = duration  # of the file, in seconds

    def clean(self):
        cleaned = super().clean()
        check_span(cleaned.get("start"), cleaned.get("end"), self.duration)
        # fastEIT refuses a driving pressure that is not above 0 (a plateau not above the PEEP): said here, per field.
        if cleaned.get("driving_pressure") is not None and cleaned["driving_pressure"] <= 0:
            self.add_error("driving_pressure", "It must be above 0.")
        peep, plateau = cleaned.get("peep"), cleaned.get("plateau")
        if plateau is not None and peep is not None and plateau <= peep:
            self.add_error("plateau", "It must be above the PEEP.")
        return cleaned


def same_names(segments):
    """Phases with the same typed name, which the export could not tell apart: a message for each name. Phases without
    a typed name are numbered by Process ("tidal", "tidal 2").

    Args:
        segments: Segment objects, saved or not.
    """
    names = Counter(s.phase_name for s in segments if s.category == Segment.Category.PHASE and s.phase_name)
    return [f'Two phases are named "{name}": give them different names.' for name, count in names.items() if count > 1]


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
