"""The tables of the app (lesson 2)."""

from django.conf import settings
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
