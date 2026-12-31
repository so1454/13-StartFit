from rest_framework import serializers

from analyses.models import AnalysisReport, SimilarCompanyMatch


class StrictIntegerField(serializers.IntegerField):
    """IntegerField rejecting booleans and non-integer floats (e.g. True, 1.7)."""

    def to_internal_value(self, data):
        if isinstance(data, (bool, float)):
            self.fail("invalid")
        if isinstance(data, str):
            stripped = data.strip()
            if not stripped.lstrip("+-").isdigit():
                self.fail("invalid")
        return super().to_internal_value(data)


class StructureRequestSerializer(serializers.Serializer):
    revision = StrictIntegerField(min_value=1, required=False)
    version_no = StrictIntegerField(min_value=1, required=False)


class AnalyzeRequestSerializer(serializers.Serializer):
    revision = StrictIntegerField(min_value=1, required=False)
    version_no = StrictIntegerField(min_value=1, required=False)
    force_refresh = serializers.BooleanField(required=False, default=False)


class SimilarCompanyMatchSerializer(serializers.ModelSerializer):
    company_id = serializers.IntegerField(source="company.pk", read_only=True)
    name = serializers.CharField(source="company.company_name", read_only=True)
    source_name = serializers.CharField(source="company.source_name", read_only=True)
    operating_status = serializers.CharField(source="company.operating_status", read_only=True)
    source_url = serializers.URLField(source="company.source_url", read_only=True)

    class Meta:
        model = SimilarCompanyMatch
        fields = (
            "id",
            "company_id",
            "name",
            "source_name",
            "operating_status",
            "source_url",
            "rank_order",
            "similarity_score",
            "axis_scores",
            "score_breakdown",
            "case_category",
            "recommendation_reason",
            "fact_summary_json",
            "comparison_json",
            "hypothesis_json",
        )


class AnalysisReportSummarySerializer(serializers.ModelSerializer):
    report_id = serializers.IntegerField(source="pk", read_only=True)
    idea_id = serializers.IntegerField(source="idea_version.idea_id", read_only=True)
    version_no = serializers.IntegerField(source="idea_version.version_no", read_only=True)
    company_scoring_mode = serializers.SerializerMethodField()
    similar_company_count = serializers.SerializerMethodField()

    def get_company_scoring_mode(self, obj):
        if isinstance(obj.track_a_handoff, dict):
            return obj.track_a_handoff.get("company_scoring_mode")
        return None

    def get_similar_company_count(self, obj):
        prefetched = getattr(obj, "_prefetched_objects_cache", {})
        if "similar_companies" in prefetched:
            return len(obj.similar_companies.all())
        return obj.similar_companies.count()

    class Meta:
        model = AnalysisReport
        fields = (
            "report_id",
            "idea_id",
            "version_no",
            "status",
            "track_b_status",
            "overall_score",
            "company_scoring_mode",
            "similar_company_count",
            "external_api_status",
            "is_fallback",
            "created_at",
        )


class AnalysisReportDetailSerializer(serializers.ModelSerializer):
    idea_id = serializers.IntegerField(source="idea_version.idea_id", read_only=True)
    idea_title = serializers.SerializerMethodField()
    author_nickname = serializers.SerializerMethodField()

    def get_author_nickname(self, obj):
        user = getattr(getattr(getattr(obj, "idea_version", None), "idea", None), "user", None)
        if not user:
            return ""
        return getattr(user, "nickname", "") or getattr(user, "username", "") or ""

    def get_idea_title(self, obj):
        handoff = obj.track_a_handoff
        snapshot = handoff.get("idea") if isinstance(handoff, dict) else None
        if isinstance(snapshot, dict) and snapshot.get("title"):
            return snapshot["title"]
        return obj.idea_version.idea.title
    version_no = serializers.IntegerField(source="idea_version.version_no", read_only=True)
    similar_companies = SimilarCompanyMatchSerializer(many=True, read_only=True)

    class Meta:
        model = AnalysisReport
        fields = (
            "id",
            "idea_id",
            "idea_title",
            "author_nickname",
            "version_no",
            "status",
            "track_b_status",
            "overall_score",
            "score_breakdown",
            "executive_summary",
            "market_tech_analysis",
            "evaluation_rationale",
            "trend_snapshot",
            "external_api_status",
            "roadmap_summary",
            "data_sources_used",
            "analysis_limitations",
            "ai_model_used",
            "is_fallback",
            "similar_companies",
            "track_a_handoff",
            "created_at",
        )
