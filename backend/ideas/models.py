from django.conf import settings
from django.db import models


class StartupIdea(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ideas"
    )
    title = models.CharField(max_length=150)
    last_issued_version_no = models.PositiveIntegerField(default=1)
    latest_version_no = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-pk"]

    def __str__(self):
        return f"{self.title} (v{self.latest_version_no})"


class IdeaVersion(models.Model):
    class PreparationStage(models.TextChoices):
        IDEA = "IDEA", "아이디어"
        PROTOTYPE = "PROTOTYPE", "프로토타입"
        MVP = "MVP", "MVP"
        REVENUE = "REVENUE", "매출 발생"

    idea = models.ForeignKey(StartupIdea, on_delete=models.CASCADE, related_name="versions")
    version_no = models.PositiveIntegerField(default=1)
    revision = models.PositiveIntegerField(default=1)
    conversation = models.JSONField(default=dict, blank=True)
    source_draft_id = models.UUIDField(null=True, unique=True, editable=False)
    analysis_started_at = models.DateTimeField(null=True, editable=False)
    problem_statement = models.TextField()
    solution_summary = models.TextField()
    target_customer = models.CharField(max_length=200)
    core_technology = models.CharField(max_length=200, blank=True, null=True)
    revenue_model = models.CharField(max_length=100, blank=True, null=True)
    preparation_stage = models.CharField(
        max_length=30, choices=PreparationStage.choices, default=PreparationStage.IDEA
    )
    has_funding_need = models.BooleanField(null=True, blank=True, default=None)
    has_mvp = models.BooleanField(null=True, blank=True, default=None)
    supplemental_inputs = models.JSONField(default=dict, blank=True)
    applicant_context = models.JSONField(default=dict, blank=True)
    structured_keywords = models.JSONField(default=dict, blank=True)
    search_queries = models.JSONField(default=dict, blank=True)
    missing_fields = models.JSONField(default=list, blank=True)
    embedding_vector = models.JSONField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["idea_id", "-version_no", "-pk"]
        constraints = [
            models.UniqueConstraint(fields=["idea", "version_no"], name="unique_idea_version_no"),
        ]

    def __str__(self):
        return f"{self.idea.title} v{self.version_no}"


class IdeaDraft(models.Model):
    id = models.UUIDField(primary_key=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    title = models.CharField(max_length=150, blank=True)
    revision = models.PositiveIntegerField(default=1)
    conversation = models.JSONField(default=dict)
    inputs = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-id"]
