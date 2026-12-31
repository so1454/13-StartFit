from django.db import transaction
from django.db.models import OuterRef, Prefetch, Subquery
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from analyses.models import AnalysisReport
from startfit.permissions import IsIdeaOwner

from .revisions import Conflict, check_revision
from .models import IdeaVersion, StartupIdea
from .serializers import (
    IdeaCreateSerializer,
    IdeaDetailSerializer,
    IdeaListSerializer,
    IdeaUpdateSerializer,
    IdeaVersionCreateSerializer,
    IdeaVersionSerializer,
)
from .services import compare_idea_versions, draft_questions


class InterviewTurnView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "interview_turn"

    def check_throttles(self, request):
        return

    def post(self, request):
        from .interview import TurnRequest, interpret_turn
        serializer = TurnRequest(data=request.data)
        serializer.is_valid(raise_exception=True)
        super().check_throttles(request)
        diagnostics = {}
        result = interpret_turn(serializer.validated_data, diagnostics=diagnostics)
        if result is None:
            return Response({"error": {
                "code": "INTERVIEW_UNAVAILABLE",
                "reason": diagnostics.get("reason", "AI_UNAVAILABLE"),
                "message": "AI 답변을 처리하지 못했어요. 입력은 유지했어요.",
            }}, status=503)
        return Response(result)


class DraftQuestionSerializer(serializers.Serializer):
    solution_summary = serializers.CharField(max_length=10000)
    extract = serializers.BooleanField(default=False)


class DraftQuestionView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai_analysis"

    def check_throttles(self, request):
        # Only count valid submissions, as for the other AI endpoints.
        return

    def post(self, request):
        serializer = DraftQuestionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        super().check_throttles(request)
        if serializer.validated_data["extract"]:
            result = draft_questions(serializer.validated_data["solution_summary"], extract=True)
            return Response(result or {"questions": {}, "inputs": {}, "summary": ""})
        questions = draft_questions(serializer.validated_data["solution_summary"])
        return Response({"questions": questions})


def _ideas_queryset():
    version_report_sq = (
        AnalysisReport.objects.filter(
            idea_version_id=OuterRef("pk"),
            status=AnalysisReport.Status.COMPLETED,
        )
        .order_by("-created_at", "-pk")
        .values("pk")[:1]
    )
    idea_report_sq = (
        AnalysisReport.objects.filter(
            idea_version__idea_id=OuterRef("pk"),
            status=AnalysisReport.Status.COMPLETED,
        )
        .order_by("-created_at", "-pk")
        .values("pk")[:1]
    )
    version_qs = IdeaVersion.objects.annotate(
        annotated_latest_report_id=Subquery(version_report_sq),
        last_analysis_status=Subquery(AnalysisReport.objects.filter(idea_version_id=OuterRef("pk"))
                                      .order_by("-created_at", "-pk").values("status")[:1])
    ).order_by("version_no")
    return StartupIdea.objects.annotate(
        annotated_latest_report_id=Subquery(idea_report_sq)
    ).prefetch_related(Prefetch("versions", queryset=version_qs))


class IdeaListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        ideas = _ideas_queryset().filter(user=request.user).order_by("-updated_at", "-pk")
        return Response(IdeaListSerializer(ideas, many=True).data, status=status.HTTP_200_OK)

    def post(self, request):
        serializer = IdeaCreateSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        idea = serializer.save()
        idea = _ideas_queryset().get(pk=idea.pk)
        return Response(IdeaListSerializer(idea).data, status=status.HTTP_201_CREATED)


class IdeaDetailView(APIView):
    permission_classes = [IsAuthenticated, IsIdeaOwner]

    def _get_idea(self, request, idea_id):
        idea = get_object_or_404(_ideas_queryset(), pk=idea_id)
        self.check_object_permissions(request, idea)
        return idea

    def get(self, request, idea_id):
        idea = self._get_idea(request, idea_id)
        return Response(IdeaDetailSerializer(idea).data, status=status.HTTP_200_OK)

    @transaction.atomic
    def patch(self, request, idea_id):
        idea = get_object_or_404(StartupIdea.objects.select_for_update(), pk=idea_id)
        self.check_object_permissions(request, idea)
        if isinstance(request.data, dict) and "revision" in request.data:
            check_revision(idea.versions.get(version_no=idea.latest_version_no), request.data["revision"])
        if idea.versions.filter(analysis_job__status__in=["QUEUED", "RUNNING"]).exists():
            raise Conflict("ANALYSIS_ACTIVE", "분석이 끝난 후 변경해주세요.")
        serializer = IdeaUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.update(idea, serializer.validated_data)
        refreshed = _ideas_queryset().get(pk=idea.pk)
        return Response(IdeaDetailSerializer(refreshed).data, status=status.HTTP_200_OK)

    @transaction.atomic
    def delete(self, request, idea_id):
        idea = get_object_or_404(StartupIdea.objects.select_for_update(), pk=idea_id)
        self.check_object_permissions(request, idea)
        expected = request.query_params.get("expected_last_version_no")
        if expected is not None:
            number = serializers.IntegerField(min_value=1).run_validation(expected)
            if list(idea.versions.values_list("version_no", flat=True)) != [number]:
                raise Conflict("VERSION_SET_CHANGED", "버전 목록이 바뀌었어요. 다시 확인해 주세요.")
            if "revision" in request.query_params:
                revision = serializers.IntegerField(min_value=1).run_validation(request.query_params["revision"])
                check_revision(idea.versions.get(version_no=number), revision)
        if idea.versions.filter(analysis_job__status__in=["QUEUED", "RUNNING"]).exists():
            raise Conflict("ANALYSIS_ACTIVE", "분석이 끝난 후 삭제해주세요.")
        idea.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class IdeaVersionCreateView(APIView):
    permission_classes = [IsAuthenticated, IsIdeaOwner]

    def post(self, request, idea_id):
        idea = get_object_or_404(StartupIdea, pk=idea_id)
        self.check_object_permissions(request, idea)

        serializer = IdeaVersionCreateSerializer(data=request.data, context={"idea": idea})
        serializer.is_valid(raise_exception=True)
        version = serializer.save()
        return Response(IdeaVersionSerializer(version).data, status=status.HTTP_201_CREATED)


class IdeaVersionCompareView(APIView):
    permission_classes = [IsAuthenticated, IsIdeaOwner]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai_analysis"

    def check_throttles(self, request):
        return

    def get(self, request, idea_id):
        idea = get_object_or_404(StartupIdea, pk=idea_id)
        self.check_object_permissions(request, idea)

        versions = list(IdeaVersion.objects.filter(idea=idea).order_by("version_no"))
        if len(versions) < 2:
            raise ValidationError({"detail": "비교하려면 최소 2개 이상의 버전이 필요합니다."})

        raw_base = request.query_params.get("base")
        raw_target = request.query_params.get("target")

        if raw_base is None and raw_target is None:
            base_version = versions[-2]
            target_version = versions[-1]
        else:
            try:
                base_no = int(raw_base) if raw_base is not None else versions[-2].version_no
                target_no = int(raw_target) if raw_target is not None else versions[-1].version_no
            except ValueError as exc:
                raise ValidationError({"detail": "base와 target은 정수 버전 번호여야 합니다."}) from exc

            by_no = {v.version_no: v for v in versions}
            base_version = by_no.get(base_no)
            target_version = by_no.get(target_no)
            if base_version is None or target_version is None:
                return Response(
                    {"error": {"code": "NOT_FOUND", "message": "요청한 버전을 찾을 수 없습니다.", "details": {}}},
                    status=status.HTTP_404_NOT_FOUND,
                )

        if base_version.version_no == target_version.version_no:
            raise ValidationError({"detail": "서로 다른 두 버전을 선택해 주세요."})

        check_quota = super().check_throttles
        comparison = compare_idea_versions(
            idea, base_version, target_version, before_ai=lambda: check_quota(request)
        )
        return Response(comparison, status=status.HTTP_200_OK)
