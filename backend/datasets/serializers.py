from rest_framework import serializers

from .models import CompanySignal, PatentRecord, StartupCompany, SupportProgram


class CompanySignalSerializer(serializers.ModelSerializer):
    class Meta:
        model = CompanySignal
        fields = (
            "id",
            "signal_type",
            "title",
            "summary",
            "source_name",
            "source_url",
            "published_at",
            "collected_at",
        )


class StartupCompanySerializer(serializers.ModelSerializer):
    summary_ko = serializers.SerializerMethodField()

    def get_summary_ko(self, company):
        if company.summary_ko is not None:
            return company.summary_ko
        if company.source_name == StartupCompany.Source.KDB_NEXTROUND:
            return company.one_liner
        return None
    class Meta:
        model = StartupCompany
        fields = (
            "id",
            "company_name",
            "summary_ko",
            "structured_customer",
            "structured_tech",
            "operating_status",
            "industry_tags",
            "country",
            "source_name",
            "collected_at",
        )


class StartupCompanyDetailSerializer(StartupCompanySerializer):
    signals = CompanySignalSerializer(many=True, read_only=True)

    class Meta(StartupCompanySerializer.Meta):
        fields = StartupCompanySerializer.Meta.fields + (
            "description",
            "homepage_url",
            "source_url",
            "structured_problem",
            "structured_bm",
            "signals",
        )


class PatentRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = PatentRecord
        fields = (
            "id",
            "application_no",
            "title",
            "abstract",
            "ipc_code",
            "applicant_name",
            "application_date",
            "legal_status",
            "detail_url",
            "updated_at",
        )


class SupportProgramSerializer(serializers.ModelSerializer):
    application_status = serializers.CharField(read_only=True)
    reference_note = serializers.SerializerMethodField()
    needs_review = serializers.SerializerMethodField()
    source_url = serializers.SerializerMethodField()
    description = serializers.SerializerMethodField()
    support_summary = serializers.SerializerMethodField()

    def get_reference_note(self, obj):
        return {
            "CLOSED": "지난 모집 참고 · 다음 일정 미확인",
            "SCHEDULED": "접수 시작 전 · 공식 공고의 일정을 확인해주세요",
            "UNKNOWN": "접수 기간 미확인 · 원문 확인 필요",
        }.get(obj.application_status)

    def get_needs_review(self, obj):
        return obj.normalization.get("needs_review", [])

    def get_source_url(self, obj):
        from .services.kstartup_client import SOURCE_URL
        return SOURCE_URL if obj.source_name == "KSTARTUP" else None

    def get_description(self, obj):
        return obj.normalization.get("description", "")

    def get_support_summary(self, obj):
        return obj.normalization.get("support_summary", "")

    class Meta:
        model = SupportProgram
        fields = (
            "id", "source_name", "external_id", "title", "organization_name",
            "program_category", "target_stage", "eligibility_summary",
            "apply_start_date", "apply_end_date", "is_always_open", "detail_url",
            "hashtags", "collected_at", "application_status", "reference_note",
            "needs_review", "source_url", "description", "support_summary",
        )
        read_only_fields = fields
