"""The admin pages for the tables of the app (lesson 3).

The admin is for whoever manages the instance: users, studies, members and patients. Recordings are created by
the upload (lesson 6) and results only by fastEIT, so here they can be looked at, not added or changed by hand.
"""

from django.contrib import admin

from .models import Analysis, BackupRun, Patient, Recording, ResultTable, Segment, Study, StudyMembership

admin.site.site_header = "CyBreath - fastEIT Studio"


class StudyMembershipInline(admin.TabularInline):
    model = StudyMembership
    extra = 1  # one empty row, to add a person


class PatientInline(admin.TabularInline):
    model = Patient
    extra = 1


@admin.register(Study)
class StudyAdmin(admin.ModelAdmin):
    list_display = ["name", "created_at"]
    search_fields = ["name"]
    inlines = [StudyMembershipInline, PatientInline]


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = ["code", "study"]
    list_filter = ["study"]
    search_fields = ["code"]


class SegmentInline(admin.TabularInline):
    model = Segment
    extra = 0


@admin.register(Recording)
class RecordingAdmin(admin.ModelAdmin):
    list_display = ["filename", "study", "patient", "label", "status", "analysable"]
    list_filter = ["study", "status", "analysable"]
    search_fields = ["filename", "label", "patient__code"]
    # What fastEIT read from the file is shown, not typed by hand.
    readonly_fields = [
        "uploaded_by",
        "created_at",
        "vendor",
        "file_format",
        "analysable",
        "fs",
        "n_frames",
        "duration",
        "signals",
    ]
    inlines = [SegmentInline]

    def has_add_permission(self, request):
        return False  # recordings are created by the upload (lesson 6)


class ResultTableInline(admin.TabularInline):
    model = ResultTable
    fields = ["phase", "name"]  # the CSV content is too long for this page

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Analysis)
class AnalysisAdmin(admin.ModelAdmin):
    list_display = ["recording", "fasteit_version", "processed_at", "approved_by", "approved_at"]
    exclude = ["review"]  # the data of the review page: hundreds of KB of numbers, not a page to read
    inlines = [ResultTableInline]

    def has_add_permission(self, request):
        return False  # results come only from fastEIT

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(BackupRun)
class BackupRunAdmin(admin.ModelAdmin):
    """The backups as the backup service recorded them (lesson 13): to look at, never to change by hand."""

    list_display = ["started_at", "ok", "file", "size", "message"]
    list_filter = ["ok"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
