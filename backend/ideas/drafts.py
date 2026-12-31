from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from analyses.serializers import StrictIntegerField
from .models import IdeaDraft, IdeaVersion, StartupIdea
from .revisions import Conflict, check_revision
from .serializers import (Conversation, IdeaCreateSerializer, PrivateVersionSerializer,
                          StrictInputSerializer, VersionInputSerializer)


class Revision(StrictInputSerializer):
    revision = StrictIntegerField(min_value=1)


class DraftBody(StrictInputSerializer):
    title = serializers.CharField(allow_blank=True, max_length=150, required=False)
    conversation = Conversation(required=False)
    inputs = serializers.DictField(required=False)

    def validate_inputs(self, value):
        # Partial answers can be inconsistent until submission. Validate field shapes only.
        fields = VersionInputSerializer().fields
        if value.keys() - fields.keys():
            raise ValidationError("등록 가능한 입력 항목만 저장할 수 있어요.")
        for key, item in value.items():
            fields[key].run_validation(item)
        return value


class DraftCreate(DraftBody):
    id = serializers.UUIDField()


class DraftChange(DraftBody, Revision):
    pass


class VersionChange(Revision):
    conversation = Conversation(required=False)

    def get_fields(self):
        fields = super().get_fields()
        for key, field in VersionInputSerializer().get_fields().items():
            field.required = False
            field.default = serializers.empty
            fields[key] = field
        return fields


class DraftSummary(serializers.ModelSerializer):
    class Meta:
        model = IdeaDraft
        fields = ("id", "title", "revision", "updated_at")


class DraftDetail(DraftSummary):
    class Meta(DraftSummary.Meta):
        fields = DraftSummary.Meta.fields + ("created_at", "conversation", "inputs")


class DraftPages(PageNumberPagination):
    page_size = 12
    page_size_query_param = "page_size"
    max_page_size = 100


def validated(cls, data):
    serializer = cls(data=data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def owned(obj, user):
    if obj.user_id != user.pk:
        raise PermissionDenied()
    return obj


class DraftListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        pages = DraftPages()
        rows = pages.paginate_queryset(IdeaDraft.objects.filter(user=request.user).only(
            *DraftSummary.Meta.fields), request)
        return pages.get_paginated_response(DraftSummary(rows, many=True).data)

    @transaction.atomic
    def post(self, request):
        data = validated(DraftCreate, request.data)
        key = data.pop("id")
        if IdeaVersion.objects.filter(source_draft_id=key, idea__user=request.user).exists():
            raise Conflict("DRAFT_SUBMITTED", "이미 등록된 초안이에요.")
        if IdeaVersion.objects.filter(source_draft_id=key).exists():
            raise PermissionDenied()
        draft, created = IdeaDraft.objects.get_or_create(pk=key, defaults={**data, "user": request.user})
        return Response(DraftDetail(owned(draft, request.user)).data, status=201 if created else 200)


class DraftDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, draft_id):
        draft = owned(get_object_or_404(IdeaDraft, pk=draft_id), request.user)
        return Response(DraftDetail(draft).data)

    @transaction.atomic
    def patch(self, request, draft_id):
        draft = owned(get_object_or_404(IdeaDraft.objects.select_for_update(), pk=draft_id), request.user)
        data = validated(DraftChange, request.data)
        check_revision(draft, data.pop("revision"))
        if not data:
            raise ValidationError("수정할 항목이 없어요.")
        for key, value in data.items():
            setattr(draft, key, value)
        draft.revision += 1
        draft.save()
        return Response(DraftDetail(draft).data)

    @transaction.atomic
    def delete(self, request, draft_id):
        draft = owned(get_object_or_404(IdeaDraft.objects.select_for_update(), pk=draft_id), request.user)
        check_revision(draft, validated(Revision, request.query_params)["revision"])
        draft.delete()
        return Response(status=204)


class SubmitDraftView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, draft_id):
        revision = validated(Revision, request.data)["revision"]
        draft = IdeaDraft.objects.select_for_update().filter(pk=draft_id).first()
        if draft is None:
            version = get_object_or_404(IdeaVersion, source_draft_id=draft_id, idea__user=request.user)
        else:
            check_revision(owned(draft, request.user), revision)
            serializer = IdeaCreateSerializer(data={**draft.inputs, "title": draft.title},
                                              context={"request": request})
            serializer.is_valid(raise_exception=True)
            version = serializer.save().versions.get(version_no=1)
            version.conversation = draft.conversation
            version.source_draft_id = draft_id
            version.save(update_fields=["conversation", "source_draft_id"])
            draft.delete()
        return Response({"idea_id": version.idea_id, "version_no": version.version_no,
                         "revision": version.revision}, status=201 if draft else 200)


class VersionEditView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def patch(self, request, idea_id, version_no):
        idea = owned(get_object_or_404(StartupIdea.objects.select_for_update(), pk=idea_id), request.user)
        version = get_object_or_404(idea.versions.select_for_update(), version_no=version_no)
        data = validated(VersionChange, request.data)
        check_revision(version, data.pop("revision"))
        if version.analysis_started_at or version.reports.exists():
            raise Conflict("ANALYSIS_STARTED", "분석을 시작한 버전은 새 버전에서 수정해 주세요.")
        if not data:
            raise ValidationError("수정할 항목이 없어요.")
        version.conversation = data.pop("conversation", version.conversation)
        # Revalidate the complete input without replacing the founder snapshot.
        fields = VersionInputSerializer().fields
        merged = {key: getattr(version, key) for key in fields}
        merged["applicant_context"] = {k: v for k, v in version.applicant_context.items()
                                       if k != "startup_stage"}
        if "applicant_context" in data:
            data["applicant_context"] = fields["applicant_context"].to_representation(data["applicant_context"])
        clean = validated(VersionInputSerializer, {**merged, **data})
        for key in clean:
            if key != "applicant_context":
                setattr(version, key, clean[key])
        version.applicant_context = {**version.applicant_context, **data.get("applicant_context", {})}
        version.structured_keywords, version.search_queries, version.missing_fields = {}, {}, []
        version.embedding_vector = None
        version.revision += 1
        version.save()
        idea.save(update_fields=["updated_at"])
        return Response(PrivateVersionSerializer(version).data)

    @transaction.atomic
    def delete(self, request, idea_id, version_no):
        idea = owned(get_object_or_404(StartupIdea.objects.select_for_update(), pk=idea_id), request.user)
        version = get_object_or_404(idea.versions.select_for_update(), version_no=version_no)
        check_revision(version, validated(Revision, request.query_params)["revision"])
        latest = (idea.versions.exclude(pk=version.pk).order_by("-version_no")
                  .values_list("version_no", flat=True).first())
        if latest is None:
            raise Conflict("LAST_VERSION", "마지막 버전이에요. 아이디어 전체 삭제 여부를 확인해 주세요.")
        if idea.versions.filter(pk=version.pk, analysis_job__status__in=["QUEUED", "RUNNING"]).exists():
            raise Conflict("ANALYSIS_ACTIVE", "분석이 끝난 후 삭제해주세요.")
        version.delete()
        idea.latest_version_no = latest
        idea.save(update_fields=["latest_version_no", "updated_at"])
        return Response(status=204)
