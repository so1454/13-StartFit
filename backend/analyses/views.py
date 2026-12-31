from django.db import transaction
from django.utils import timezone
from ideas.revisions import check_revision
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from analyses.models import AnalysisJob, AnalysisReport, SimilarCompanyMatch
from analyses import jobs
from analyses.track_b.storage import TrackBConflict
from analyses.serializers import (
    AnalysisReportDetailSerializer,
    AnalysisReportSummarySerializer,
    AnalyzeRequestSerializer,
    SimilarCompanyMatchSerializer,
    StructureRequestSerializer,
)
from analyses.services.orchestrator import final_report_ready, get_reusable_report, run_idea_analysis
from analyses.services.report_builder import finalize_report
from analyses.track_b.api import result_payload
from analyses.services.report_language import present_risk
from analyses.services.structurer import structure_idea_version
from analyses.services.version_review import resolve_version_review
from ideas.models import IdeaVersion, StartupIdea
from ideas.validators import validate_stored_choices
from startfit.permissions import IsIdeaOwner


class IdeaStructureView(APIView):
    permission_classes = [IsAuthenticated, IsIdeaOwner]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai_analysis"

    def check_throttles(self, request):
        return

    def post(self, request, idea_id):
        idea = get_object_or_404(StartupIdea, pk=idea_id)
        self.check_object_permissions(request, idea)

        serializer = StructureRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        version_no = serializer.validated_data.get("version_no", idea.latest_version_no)

        idea_version = get_object_or_404(
            IdeaVersion.objects.select_related("idea", "idea__user"),
            idea=idea,
            version_no=version_no,
        )
        check_revision(idea_version, serializer.validated_data.get("revision", idea_version.revision))
        validate_stored_choices(idea_version)
        if AnalysisJob.objects.filter(version=idea_version, status__in=jobs.ACTIVE).exists():
            raise TrackBConflict("분석 진행 중에는 구조화를 다시 실행할 수 없어요.")
        super().check_throttles(request)
        result = structure_idea_version(idea_version)
        return Response(result, status=status.HTTP_200_OK)


class IdeaAnalyzeView(APIView):
    permission_classes = [IsAuthenticated, IsIdeaOwner]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai_analysis"

    def check_throttles(self, request):
        return

    def post(self, request, idea_id):
        idea = get_object_or_404(StartupIdea, pk=idea_id)
        self.check_object_permissions(request, idea)

        serializer = AnalyzeRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        version_no = serializer.validated_data.get("version_no", idea.latest_version_no)
        force_refresh = serializer.validated_data.get("force_refresh", False)

        # Keep network calls outside the transaction. A rejected request must not freeze editing.
        with transaction.atomic():
            idea_version = get_object_or_404(
                IdeaVersion.objects.select_for_update().select_related("idea", "idea__user"),
                idea=idea, version_no=version_no,
            )
            check_revision(idea_version, serializer.validated_data.get("revision", idea_version.revision))
            validate_stored_choices(idea_version)
            asynchronous = request.headers.get("Prefer") == "respond-async"
            previous = AnalysisJob.objects.filter(version=idea_version)
            jobs.expire(previous)
            active = previous.filter(status__in=jobs.ACTIVE).first()
            if active:
                if not asynchronous:
                    raise TrackBConflict("이 버전의 분석이 진행 중이에요.")
                return Response(jobs.payload(active), status=202)
            ready = final_report_ready(get_reusable_report(idea_version))
            if ready and previous.filter(status="FAILED", force_refresh=True).exists():
                # Retry a refresh that failed before a new Track A snapshot was written.
                force_refresh = True
            if force_refresh or not ready:
                super().check_throttles(request)
                if not idea_version.analysis_started_at:
                    idea_version.analysis_started_at = timezone.now()
                    idea_version.save(update_fields=["analysis_started_at"])
                if asynchronous:
                    job = jobs.enqueue(idea_version, force_refresh)
                    return Response(jobs.payload(job), status=202)

        report, cached = run_idea_analysis(idea_version, force_refresh=force_refresh)
        if not final_report_ready(report):
            report = finalize_report(report, requester_id=request.user.pk)
            cached = False
        summary = AnalysisReportSummarySerializer(report).data
        payload = {
            "report_id": summary["report_id"],
            "idea_id": summary["idea_id"],
            "version_no": summary["version_no"],
            "status": summary["status"],
            "track_b_status": summary["track_b_status"],
            "cached": cached,
            "overall_score": summary["overall_score"],
            "company_scoring_mode": summary["company_scoring_mode"],
            "similar_company_count": summary["similar_company_count"],
            "external_api_status": summary["external_api_status"],
            "is_fallback": summary["is_fallback"],
            "created_at": summary["created_at"],
        }
        return Response(
            payload,
            status=status.HTTP_200_OK if cached else status.HTTP_201_CREATED,
        )


class IdeaReportListView(ListAPIView):
    serializer_class = AnalysisReportSummarySerializer
    permission_classes = [IsAuthenticated, IsIdeaOwner]

    def get_queryset(self):
        idea = get_object_or_404(StartupIdea, pk=self.kwargs["idea_id"])
        self.check_object_permissions(self.request, idea)
        return (
            AnalysisReport.objects.filter(idea_version__idea=idea)
            .select_related("idea_version")
            .prefetch_related("similar_companies")
            .order_by("-created_at", "-pk")
        )


class AnalysisReportDetailView(RetrieveAPIView):
    queryset = AnalysisReport.objects.select_related(
        "idea_version", "idea_version__idea"
    ).prefetch_related("similar_companies__company")
    serializer_class = AnalysisReportDetailSerializer
    permission_classes = [IsAuthenticated, IsIdeaOwner]
    lookup_url_kwarg = "report_id"

    @transaction.atomic
    def retrieve(self, request, *args, **kwargs):
        report = self.get_object()
        result = result_payload(report)
        data = self.get_serializer(report).data
        for key in ("result_available", "result_is_current", "risk_assessments",
                    "risk_gaps", "recommendations", "program_recommendations",
                    "patent_recommendations", "program_discovery_summary", "patent_review_summary"):
            data[key] = result[key]
        if data["risk_assessments"]:
            data["risk_assessments"] = [present_risk(row) for row in data["risk_assessments"]]
        data["version_review"] = resolve_version_review(report)
        return Response(data)


class AnalysisReportCompanyListView(ListAPIView):
    serializer_class = SimilarCompanyMatchSerializer
    permission_classes = [IsAuthenticated, IsIdeaOwner]

    def get_queryset(self):
        report = get_object_or_404(
            AnalysisReport.objects.select_related("idea_version__idea"),
            pk=self.kwargs["report_id"],
        )
        self.check_object_permissions(self.request, report)
        return SimilarCompanyMatch.objects.filter(report=report).select_related("company").order_by(
            "rank_order", "pk"
        )
