from django.shortcuts import get_object_or_404
from django.db import transaction
from django.db.models import F
from rest_framework import serializers

from analyses.models import AnalysisReport
from ideas.models import IdeaVersion, StartupIdea
from ideas.revisions import check_revision
from ideas.validators import validate_version_choices


class IdeaVersionSerializer(serializers.ModelSerializer):
    latest_report_id = serializers.SerializerMethodField()

    def get_latest_report_id(self, obj):
        if hasattr(obj, "annotated_latest_report_id"):
            return obj.annotated_latest_report_id
        report = (
            AnalysisReport.objects.filter(
                idea_version=obj,
                status=AnalysisReport.Status.COMPLETED,
            )
            .order_by("-created_at", "-pk")
            .first()
        )
        return report.pk if report else None

    class Meta:
        model = IdeaVersion
        fields = (
            "id",
            "version_no", "revision", "analysis_started_at",
            "problem_statement",
            "solution_summary",
            "target_customer",
            "core_technology",
            "revenue_model",
            "preparation_stage",
            "has_funding_need",
            "has_mvp",
            "applicant_context",
            "supplemental_inputs",
            "structured_keywords",
            "search_queries",
            "missing_fields",
            "latest_report_id",
            "created_at",
        )


class StrictInputSerializer(serializers.Serializer):
    def to_internal_value(self, data):
        if isinstance(data, dict):
            unknown = data.keys() - self.fields.keys()
            if unknown:
                raise serializers.ValidationError({key: "지원하지 않는 필드입니다." for key in unknown})
        return super().to_internal_value(data)


class Message(StrictInputSerializer):
    role = serializers.ChoiceField(choices=["user", "assistant"])
    content = serializers.CharField(max_length=10000, trim_whitespace=False)


class PendingCostInput(StrictInputSerializer):
    raw = serializers.CharField(max_length=2000, trim_whitespace=False)
    editing = serializers.BooleanField(default=False)


class InterviewFollowup(StrictInputSerializer):
    intent = serializers.ChoiceField(choices=["QUESTION", "UNCERTAIN", "CLARIFY", "OUT_OF_SCOPE", "DEFER", "ANSWER"])
    reply = serializers.CharField(max_length=12000)
    value = serializers.CharField(max_length=10000, required=False, allow_blank=True)
    original = serializers.CharField(max_length=10000, required=False, allow_blank=True)
    confirming = serializers.BooleanField(default=False)
    defer = serializers.BooleanField(default=False)


class ConversationInputState(StrictInputSerializer):
    raw_answers = serializers.DictField(
        child=serializers.CharField(max_length=10000, allow_blank=True, trim_whitespace=False),
        required=False,
    )
    manual_fields = serializers.ListField(
        child=serializers.CharField(max_length=150), max_length=100, required=False,
    )
    absent_fields = serializers.ListField(
        child=serializers.CharField(max_length=150), max_length=100, required=False,
    )
    pending_costs = serializers.DictField(child=PendingCostInput(), required=False)
    interview = serializers.DictField(child=InterviewFollowup(), required=False)

    def validate(self, data):
        for name in ("raw_answers", "pending_costs", "interview"):
            values = data.get(name, {})
            if len(values) > 100 or any(len(key) > 150 for key in values):
                raise serializers.ValidationError("입력 상태의 항목 수나 이름이 너무 길어요.")
        if set(data.get("pending_costs", {})) - {"funding.expected_cost", "funding.available_budget"}:
            raise serializers.ValidationError("비용 입력 항목을 확인해주세요.")
        return data


class Conversation(StrictInputSerializer):
    messages = Message(many=True)
    summary = serializers.CharField(allow_blank=True)
    input_state = ConversationInputState(required=False)


class SupplementalAnswerSerializer(StrictInputSerializer):
    answer_status = serializers.ChoiceField(choices=["ANSWERED", "NONE", "UNKNOWN", "UNANSWERED"])
    value = serializers.JSONField(allow_null=True, default=None)
    selected_option = serializers.CharField(required=False, max_length=100)

    def validate(self, attrs):
        value = attrs["value"]
        if attrs["answer_status"] == "ANSWERED":
            if value is None or (isinstance(value, str) and not value.strip()) or value in ([], {}):
                raise serializers.ValidationError("ANSWERED에는 응답값이 필요합니다.")
        elif value is not None:
            raise serializers.ValidationError("ANSWERED 외의 응답값은 null이어야 합니다.")
        return attrs


class SupplementalInputsSerializer(StrictInputSerializer):
    confirmed_fields = serializers.ListField(child=serializers.CharField(max_length=150), required=False)
    responses = serializers.DictField(child=SupplementalAnswerSerializer(), default=dict)


class ApplicantContextSerializer(StrictInputSerializer):
    business_region = serializers.CharField(max_length=100, allow_null=True, default=None)
    founded_on = serializers.DateField(allow_null=True, default=None)
    team_size = serializers.IntegerField(min_value=1, allow_null=True, default=None)


class VersionInputSerializer(serializers.Serializer):
    problem_statement = serializers.CharField()
    solution_summary = serializers.CharField()
    target_customer = serializers.CharField(max_length=200)
    core_technology = serializers.CharField(max_length=200, required=False, allow_blank=True, allow_null=True)
    revenue_model = serializers.CharField(max_length=100, required=False, allow_blank=True, allow_null=True)
    preparation_stage = serializers.ChoiceField(
        choices=IdeaVersion.PreparationStage.choices,
    )
    has_funding_need = serializers.BooleanField(allow_null=True, default=None)
    has_mvp = serializers.BooleanField(allow_null=True, default=None)
    supplemental_inputs = SupplementalInputsSerializer(default=dict)
    applicant_context = ApplicantContextSerializer(default=dict)

    def validate(self, attrs):
        responses = attrs["supplemental_inputs"].get("responses", {})
        from analyses.track_b.contracts import FIELDS, RiskInputError, response
        for path, answer in responses.items():
            group, _, name = path.partition(".")
            kind = bool if path == "program_opt_in" else FIELDS.get(group, {}).get(name)
            if kind is not None:
                try:
                    response({k: answer[k] for k in ("answer_status", "value")}, kind)
                except RiskInputError:
                    raise serializers.ValidationError({path: "보완 답변 형식을 확인해 주세요."})
        for field in ("funding.estimated_cost", "funding.available_budget"):
            amount = responses.get(field, {}).get("value")
            if amount is not None and (type(amount) is not int or amount < 0):
                raise serializers.ValidationError({field: "0 이상의 원화 정수를 입력해 주세요."})
        for key in ("has_mvp", "has_funding_need"):
            if key in responses:
                answer = responses[key]
                value = answer["value"]
                if key == "has_mvp" and answer["answer_status"] == "NONE":
                    value = False
                if value is not None and not isinstance(value, bool):
                    raise serializers.ValidationError({key: "참 또는 거짓으로 입력해 주세요."})
                if key in self.initial_data and attrs[key] is not value:
                    raise serializers.ValidationError({key: "보완 답변과 입력값이 다릅니다."})
                attrs[key] = value
        validate_version_choices(
            preparation_stage=attrs["preparation_stage"],
            has_mvp=attrs["has_mvp"],
            has_funding_need=attrs["has_funding_need"],
            supplemental_inputs=attrs["supplemental_inputs"],
        )
        return attrs

    def snapshot(self, data, user):
        context = ApplicantContextSerializer(data["applicant_context"]).data
        return {
            "applicant_context": {**context, "startup_stage": user.startup_stage},
            "supplemental_inputs": data["supplemental_inputs"],
        }


class IdeaCreateSerializer(VersionInputSerializer):
    title = serializers.CharField(max_length=150)

    def _clean_text(self, value):
        cleaned = (value or "").strip()
        if not cleaned:
            raise serializers.ValidationError("필수 입력 항목입니다.")
        return cleaned

    def validate_title(self, value):
        return self._clean_text(value)

    def validate_problem_statement(self, value):
        return self._clean_text(value)

    def validate_solution_summary(self, value):
        return self._clean_text(value)

    def validate_target_customer(self, value):
        return self._clean_text(value)

    def create(self, validated_data):
        user = self.context["request"].user
        with transaction.atomic():
            idea = StartupIdea.objects.create(
                user=user,
                title=validated_data["title"],
                latest_version_no=1,
            )
            IdeaVersion.objects.create(
                idea=idea,
                version_no=1,
                **self.snapshot(validated_data, user),
                problem_statement=validated_data["problem_statement"],
                solution_summary=validated_data["solution_summary"],
                target_customer=validated_data["target_customer"],
                core_technology=(validated_data.get("core_technology") or "").strip() or None,
                revenue_model=(validated_data.get("revenue_model") or "").strip() or None,
                preparation_stage=validated_data["preparation_stage"],
                has_funding_need=validated_data["has_funding_need"],
                has_mvp=validated_data["has_mvp"],
            )
        return idea


class IdeaListSerializer(serializers.ModelSerializer):
    current_version = serializers.SerializerMethodField()
    latest_report_id = serializers.SerializerMethodField()

    def _get_latest_version(self, obj):
        versions = list(obj.versions.all())
        if not versions:
            return None
        return next((v for v in versions if v.version_no == obj.latest_version_no), versions[0])

    def get_current_version(self, obj):
        version = self._get_latest_version(obj)
        return IdeaVersionSerializer(version).data if version else None

    def get_latest_report_id(self, obj):
        if hasattr(obj, "annotated_latest_report_id"):
            return obj.annotated_latest_report_id
        report = (
            AnalysisReport.objects.filter(
                idea_version__idea=obj,
                status=AnalysisReport.Status.COMPLETED,
            )
            .order_by("-created_at", "-pk")
            .first()
        )
        return report.pk if report else None

    class Meta:
        model = StartupIdea
        fields = (
            "id",
            "title",
            "latest_version_no",
            "current_version",
            "latest_report_id",
            "created_at",
            "updated_at",
        )


class PrivateVersionSerializer(IdeaVersionSerializer):
    last_analysis_status = serializers.CharField(read_only=True, default=None)

    class Meta(IdeaVersionSerializer.Meta):
        fields = IdeaVersionSerializer.Meta.fields + ("conversation", "last_analysis_status")


class IdeaDetailSerializer(serializers.ModelSerializer):
    versions = PrivateVersionSerializer(many=True, read_only=True)
    latest_report_id = serializers.SerializerMethodField()

    def get_latest_report_id(self, obj):
        if hasattr(obj, "annotated_latest_report_id"):
            return obj.annotated_latest_report_id
        report = (
            AnalysisReport.objects.filter(
                idea_version__idea=obj,
                status=AnalysisReport.Status.COMPLETED,
            )
            .order_by("-created_at", "-pk")
            .first()
        )
        return report.pk if report else None

    class Meta:
        model = StartupIdea
        fields = (
            "id",
            "title",
            "latest_version_no",
            "latest_report_id",
            "versions",
            "created_at",
            "updated_at",
        )


class IdeaUpdateSerializer(serializers.Serializer):
    DISALLOWED_BODY_FIELDS = (
        "problem_statement",
        "solution_summary",
        "target_customer",
        "core_technology",
        "revenue_model",
        "preparation_stage",
        "has_funding_need",
        "has_mvp",
        "applicant_context",
        "supplemental_inputs",
    )
    title = serializers.CharField(max_length=150, required=False)

    def validate(self, attrs):
        raw_input = self.initial_data if isinstance(self.initial_data, dict) else {}
        disallowed = [field for field in self.DISALLOWED_BODY_FIELDS if field in raw_input]
        if disallowed:
            raise serializers.ValidationError(
                {
                    field: [
                        "아이디어 본문 수정은 PATCH가 아닌 새 버전 생성(POST /api/v1/ideas/{id}/versions/)을 이용해 주세요."
                    ]
                    for field in disallowed
                }
            )
        if "title" not in attrs:
            raise serializers.ValidationError({"title": ["수정할 제목을 입력해 주세요."]})
        cleaned_title = attrs["title"].strip()
        if not cleaned_title:
            raise serializers.ValidationError({"title": ["제목을 비워둘 수 없습니다."]})
        attrs["title"] = cleaned_title
        return attrs

    @transaction.atomic
    def update(self, instance, validated_data):
        if instance.title == validated_data["title"]:
            return instance
        instance.title = validated_data["title"]
        instance.save(update_fields=["title", "updated_at"])
        # The shared title feeds both AI-01 and the embedding for every version.
        instance.versions.update(
            revision=F("revision") + 1,
            structured_keywords={}, search_queries={}, missing_fields=[], embedding_vector=None
        )
        return instance


class IdeaVersionCreateSerializer(VersionInputSerializer):
    conversation = Conversation(required=False)
    source_version_no = serializers.IntegerField(min_value=1, required=False)
    source_revision = serializers.IntegerField(min_value=1, required=False)

    def validate(self, attrs):
        if ("source_version_no" in attrs) != ("source_revision" in attrs):
            raise serializers.ValidationError("복사할 버전과 수정 번호를 함께 지정해 주세요.")
        return super().validate(attrs)

    def create(self, validated_data):
        idea = self.context["idea"]
        with transaction.atomic():
            locked = get_object_or_404(StartupIdea.objects.select_for_update(), pk=idea.pk)
            if "source_version_no" in validated_data:
                source = get_object_or_404(locked.versions.select_for_update(),
                                           version_no=validated_data["source_version_no"])
                check_revision(source, validated_data["source_revision"])
            next_no = max(locked.last_issued_version_no, locked.latest_version_no) + 1
            version = IdeaVersion.objects.create(
                idea=locked,
                version_no=next_no,
                conversation=validated_data.get("conversation", {}),
                **self.snapshot(validated_data, locked.user),
                problem_statement=validated_data["problem_statement"].strip(),
                solution_summary=validated_data["solution_summary"].strip(),
                target_customer=validated_data["target_customer"].strip(),
                core_technology=(validated_data.get("core_technology") or "").strip() or None,
                revenue_model=(validated_data.get("revenue_model") or "").strip() or None,
                preparation_stage=validated_data["preparation_stage"],
                has_funding_need=validated_data["has_funding_need"],
                has_mvp=validated_data["has_mvp"],
            )
            locked.latest_version_no = next_no
            locked.last_issued_version_no = next_no
            locked.save(update_fields=["latest_version_no", "last_issued_version_no", "updated_at"])
        return version
