"""Track B persistence; registered through analyses.models."""
from django.core.exceptions import ValidationError
from django.db import models


class IdeaRiskGap(models.Model):
    class RiskType(models.TextChoices):
        FUNDING_GAP = "FUNDING_GAP"
        TECH_VALIDATION_GAP = "TECH_VALIDATION_GAP"
        COMPETITION_OVERLAP = "COMPETITION_OVERLAP"
        TECH_DIFF_REVIEW = "TECH_DIFF_REVIEW"
        MARKET_VALIDATION_GAP = "MARKET_VALIDATION_GAP"

    class Severity(models.TextChoices):
        HIGH = "HIGH"
        MEDIUM = "MEDIUM"
        LOW = "LOW"

    report = models.ForeignKey("analyses.AnalysisReport", on_delete=models.CASCADE, related_name="risk_gaps")
    risk_type = models.CharField(max_length=30, choices=RiskType.choices)
    severity = models.CharField(max_length=10, choices=Severity.choices)
    title = models.CharField(max_length=200)
    evidence_fact = models.TextField()
    hypothesis_detail = models.TextField()
    priority_rank = models.PositiveIntegerField()

    class Meta:
        app_label = "analyses"
        ordering = ["priority_rank", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["report", "risk_type"], name="unique_report_risk_type"),
        ]


class ActionRecommendation(models.Model):
    class ActionType(models.TextChoices):
        SUPPORT_PROGRAM = "SUPPORT_PROGRAM"
        RND_PROGRAM = "RND_PROGRAM"
        PATENT_REVIEW = "PATENT_REVIEW"
        BENCHMARK_TASK = "BENCHMARK_TASK"
        MARKET_VALIDATION = "MARKET_VALIDATION"

    report = models.ForeignKey("analyses.AnalysisReport", on_delete=models.CASCADE, related_name="recommendations")
    risk_gap = models.ForeignKey(IdeaRiskGap, on_delete=models.SET_NULL, null=True, blank=True, related_name="recommendations")
    support_program = models.ForeignKey("datasets.SupportProgram", on_delete=models.SET_NULL, null=True, blank=True)
    patent = models.ForeignKey("datasets.PatentRecord", on_delete=models.SET_NULL, null=True, blank=True)
    task_key = models.CharField(max_length=250)
    task_fingerprint = models.CharField(max_length=64)
    action_type = models.CharField(max_length=30, choices=ActionType.choices)
    title = models.CharField(max_length=250)
    description = models.TextField()
    match_reason = models.TextField()
    relevance_score = models.FloatField(null=True, blank=True)
    priority_rank = models.PositiveIntegerField()
    details = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)
    is_completed = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        app_label = "analyses"
        ordering = ["priority_rank", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["report", "task_key", "task_fingerprint"], name="unique_report_task_revision"),
            models.UniqueConstraint(fields=["report", "task_key"], condition=models.Q(is_active=True), name="unique_active_report_task"),
            models.CheckConstraint(
                condition=(models.Q(is_completed=True, completed_at__isnull=False)
                           | models.Q(is_completed=False, completed_at__isnull=True)),
                name="task_completion_timestamp",
            ),
            models.CheckConstraint(
                condition=(models.Q(relevance_score__isnull=True)
                           | models.Q(relevance_score__gte=0, relevance_score__lte=1)),
                name="task_relevance_range",
            ),
        ]

    def clean(self):
        super().clean()
        if self.risk_gap_id and self.risk_gap.report_id != self.report_id:
            raise ValidationError({"risk_gap": "같은 보고서의 리스크만 연결할 수 있습니다."})
