from django.core.validators import URLValidator
from django.db import models
from django.utils import timezone

public_url = URLValidator(schemes=["http", "https"])


class StartupCompany(models.Model):
    class Source(models.TextChoices):
        KDB_NEXTROUND = "KDB_NEXTROUND"
        YC_OSS = "YC_OSS"
        KSTARTUP_CERT = "KSTARTUP_CERT"
        VENTURE_API = "VENTURE_API"
        FSC_CORP = "FSC_CORP"

    class OperatingStatus(models.TextChoices):
        ACTIVE = "ACTIVE"
        INACTIVE = "INACTIVE"
        CLOSED = "CLOSED"
        ACQUIRED = "ACQUIRED"
        PUBLIC = "PUBLIC"
        PAUSED = "PAUSED"
        UNKNOWN = "UNKNOWN"

    source_name = models.CharField(max_length=30, choices=Source.choices, db_index=True)
    external_id = models.CharField(max_length=100)
    company_name = models.CharField(max_length=200, db_index=True)
    one_liner = models.CharField(max_length=300, blank=True, null=True)
    summary_ko = models.TextField(blank=True, null=True)
    description = models.TextField()
    homepage_url = models.URLField(max_length=500, blank=True, null=True, validators=[public_url])
    country = models.CharField(max_length=10, blank=True)
    operating_status = models.CharField(
        max_length=20, choices=OperatingStatus.choices, default=OperatingStatus.UNKNOWN, db_index=True
    )
    industry_tags = models.JSONField(default=list, blank=True)
    structured_customer = models.CharField(max_length=200, blank=True, null=True)
    structured_problem = models.TextField(blank=True, null=True)
    structured_tech = models.CharField(max_length=200, blank=True, null=True)
    structured_bm = models.CharField(max_length=100, blank=True, null=True)
    embedding_index = models.PositiveIntegerField(blank=True, null=True, db_index=True)
    embedding_artifact = models.CharField(max_length=64, blank=True)
    source_url = models.URLField(max_length=500, validators=[public_url])
    collected_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["source_name", "external_id"], name="unique_company_source_id"
            ),
        ]


class CompanySignal(models.Model):
    class Kind(models.TextChoices):
        NAVER_NEWS = "NAVER_NEWS"
        NAVER_TREND = "NAVER_TREND"
        DART_FINANCE = "DART_FINANCE"
        NTS_STATUS = "NTS_STATUS"
        VENTURE_CERT = "VENTURE_CERT"

    company = models.ForeignKey(StartupCompany, on_delete=models.CASCADE, related_name="signals")
    signal_type = models.CharField(max_length=30, choices=Kind.choices, db_index=True)
    title = models.CharField(max_length=300)
    summary = models.TextField()
    raw_payload = models.JSONField(default=dict, blank=True)
    source_name = models.CharField(max_length=50)
    source_url = models.URLField(max_length=500, blank=True, null=True, validators=[public_url])
    published_at = models.DateField(blank=True, null=True)
    collected_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-collected_at", "-pk"]


class PatentRecord(models.Model):
    source_name = models.CharField(max_length=30, default="KIPRIS_PLUS")
    application_no = models.CharField(max_length=50, unique=True)
    title = models.CharField(max_length=300)
    abstract = models.TextField(blank=True)
    ipc_code = models.CharField(max_length=50, blank=True, null=True)
    applicant_name = models.CharField(max_length=150, blank=True, null=True)
    application_date = models.DateField(blank=True, null=True)
    legal_status = models.CharField(max_length=30, blank=True, null=True)
    detail_url = models.URLField(max_length=500, blank=True, null=True, validators=[public_url])
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-application_date", "-pk"]

    def __str__(self):
        return f"{self.application_no} - {self.title[:40]}"


class PatentSearchCache(models.Model):
    query_keyword = models.CharField(max_length=100, unique=True)
    total_count = models.PositiveIntegerField(default=0)
    cached_at = models.DateTimeField(default=timezone.now, db_index=True)
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        ordering = ["-cached_at", "-pk"]

    def __str__(self):
        return f"{self.query_keyword} ({self.total_count})"


class PatentSearchCacheItem(models.Model):
    cache = models.ForeignKey(PatentSearchCache, on_delete=models.CASCADE, related_name="items")
    patent = models.ForeignKey(PatentRecord, on_delete=models.CASCADE, related_name="cache_items")
    rank_order = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["rank_order", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["cache", "patent"], name="unique_patent_cache_item"
            ),
        ]


class SupportProgram(models.Model):
    class Source(models.TextChoices):
        KSTARTUP = "KSTARTUP", "K-Startup"
        BIZINFO = "BIZINFO", "기업마당"

    class Category(models.TextChoices):
        FUNDING = "FUNDING", "사업화·자금"
        RND = "RND", "기술개발"
        PROTOTYPE = "PROTOTYPE", "시제품"
        MENTORING = "MENTORING", "멘토링·교육"
        GLOBAL = "GLOBAL", "해외진출"

    class TargetStage(models.TextChoices):
        PRE_STARTUP = "PRE_STARTUP", "예비창업"
        EARLY = "EARLY", "초기창업"
        GROWTH = "GROWTH", "성장"
        ALL = "ALL", "전체"

    source_name = models.CharField(max_length=30, choices=Source.choices)
    external_id = models.CharField(max_length=100)
    title = models.CharField(max_length=300, db_index=True)
    organization_name = models.CharField(max_length=150, blank=True, null=True)
    program_category = models.CharField(max_length=30, choices=Category.choices, blank=True, null=True, db_index=True)
    target_stage = models.CharField(max_length=30, choices=TargetStage.choices, blank=True, null=True)
    eligibility_summary = models.TextField(blank=True)
    apply_start_date = models.DateField(blank=True, null=True)
    apply_end_date = models.DateField(blank=True, null=True, db_index=True)
    is_always_open = models.BooleanField(default=False)
    detail_url = models.URLField(max_length=500, blank=True, null=True, validators=[public_url])
    hashtags = models.JSONField(default=list, blank=True)
    embedding_vector = models.JSONField(blank=True, null=True)
    source_payload = models.JSONField(default=dict, blank=True)
    collected_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-apply_start_date", "-collected_at", "-pk"]
        constraints = [
            models.UniqueConstraint(fields=["source_name", "external_id"], name="unique_program_source_id"),
        ]

    @property
    def normalization(self):
        payload = self.source_payload if isinstance(self.source_payload, dict) else {}
        value = payload.get("normalization", {})
        return value if isinstance(value, dict) else {}

    @property
    def application_status(self):
        from .services.program_status import application_status
        return application_status(
            self.apply_start_date, self.apply_end_date, self.is_always_open,
            self.normalization.get("recruiting_flag"), timezone.localdate(),
            self.normalization.get("period_valid") is True,
        )

    def __str__(self):
        return self.title
