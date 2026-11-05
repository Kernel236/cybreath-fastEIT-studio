"""The forms of the app: Django checks what the browser sends before a view uses it."""

from pathlib import Path

from django import forms

from .models import Study

# The files fastEIT can open: Dräger .bin (and .eit, kept but not analysable), Timpel .csv, .txt and .asc.
EIT_EXTENSIONS = {".bin", ".eit", ".csv", ".txt", ".asc"}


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
