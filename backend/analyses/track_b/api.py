"""Owner-only Track B result and task progress endpoints."""
from copy import deepcopy
from datetime import date
import logging

from django.db import transaction
from django.http import Http404
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .contracts import RiskInputError
from .program_discovery import selected_program_detail
from .models import ActionRecommendation
from .storage import (
    owned_report, result_available, result_current, set_task_completion, store_saved_report,
)

logger = logging.getLogger(__name__)


class StorageUnavailable(APIException):
    status_code = 503
    default_detail = "결과를 저장하지 못했어요. 잠시 후 다시 시도해주세요."
    default_code = "track_b_storage_unavailable"


def strict_body(data, allowed, *, required=()):
    if not isinstance(data, dict) or set(data) - set(allowed) or set(required) - set(data):
        raise ValidationError("허용된 항목만 JSON 객체로 보내주세요.")
    for name, value in data.items():
        if type(value) is not bool:
            raise ValidationError({name: "true 또는 false로 보내주세요."})
    return data


def serialize_risk(row):
    return {key: getattr(row, key) for key in (
        "id", "report_id", "risk_type", "severity", "title", "evidence_fact", "hypothesis_detail", "priority_rank",
    )}


def serialize_task(row):
    result = deepcopy(row.details)
    result.update({key: getattr(row, key) for key in (
        "id", "report_id", "risk_gap_id", "support_program_id", "patent_id", "task_key",
        "action_type", "title", "description", "match_reason", "relevance_score", "priority_rank",
        "is_active", "is_completed",
    )})
    result["completed_at"] = row.completed_at.isoformat() if row.completed_at else None
    deadline = result.get("official_deadline")
    result["deadline_note"] = None
    if deadline and date.fromisoformat(deadline) < timezone.localdate():
        result["deadline_note"] = "저장 당시 마감일이 지났어요. 최신 공식 공고를 확인해주세요."
    return result


@transaction.atomic
def result_payload(report, *, include_inactive=False):
    # Read the snapshot and task progress in one consistent database transaction.
    report = owned_report(report.pk, report.idea_version.idea.user_id, lock=True)
    available = result_available(report)
    payload = {
        "report_id": report.pk, "status": report.status, "track_b_status": report.track_b_status,
        "result_available": available, "result_is_current": result_current(report),
        "risk_assessments": None, "risk_gaps": None, "recommendations": None,
        "program_recommendations": None, "reference_programs": None, "upcoming_programs": None,
        "program_discovery_summary": None, "patent_recommendations": None, "patent_review_summary": None, "result": None,
    }
    if available:
        snapshot = deepcopy(report.track_b_result)
        risks = [serialize_risk(row) for row in report.risk_gaps.all()]
        rows = report.recommendations.all()
        if not include_inactive:
            rows = rows.filter(is_active=True)
        tasks = [serialize_task(row) for row in rows]
        # Progress belongs to the task rows, never to the original calculation's false defaults.
        snapshot.update(risk_gaps=risks, recommendations=tasks)
        payload.update(result=snapshot, risk_assessments=snapshot["risk_assessments"],
                       risk_gaps=risks, recommendations=tasks,
                       program_recommendations=snapshot["program_recommendations"],
                       reference_programs=snapshot.get("reference_programs"),
                       upcoming_programs=snapshot.get("upcoming_programs"),
                       program_discovery_summary=snapshot.get("program_discovery_summary"),
                       patent_recommendations=snapshot.get("patent_recommendations"),
                       patent_review_summary=snapshot.get("patent_review_summary"))
    return payload


class TrackBResultView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, report_id):
        return Response(result_payload(owned_report(report_id, request.user.pk)))

    def post(self, request, report_id):
        # Resolve ownership before parsing or calculating private results.
        owned_report(report_id, request.user.pk)
        body = strict_body(request.data, {"force_refresh", "programs_requested"})
        try:
            report, cached = store_saved_report(
                report_id, requester_id=request.user.pk,
                force_refresh=body.get("force_refresh", False),
                programs_requested=body.get("programs_requested"),
            )
        except RiskInputError as exc:
            raise ValidationError({"input_code": exc.code, "message": str(exc)}) from None
        except (APIException, Http404):
            raise
        except Exception:
            # Do not log inputs, credentials, provider errors, or stack locals.
            logger.error("Track B persistence failed for report_id=%s", report_id)
            raise StorageUnavailable() from None
        return Response({**result_payload(report), "cached": cached}, status=200 if cached else 201)


class TrackBRiskListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, report_id):
        payload = result_payload(owned_report(report_id, request.user.pk))
        return Response({key: payload[key] for key in (
            "report_id", "status", "track_b_status", "result_available", "result_is_current",
            "risk_assessments", "risk_gaps",
        )})


class TrackBRecommendationListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, report_id):
        report = owned_report(report_id, request.user.pk)
        option = request.query_params.get("include_inactive", "false")
        if option not in {"true", "false"}:
            raise ValidationError({"include_inactive": "true 또는 false로 보내주세요."})
        payload = result_payload(report, include_inactive=option == "true")
        return Response({key: payload[key] for key in (
            "report_id", "status", "track_b_status", "result_available", "result_is_current",
            "recommendations", "program_recommendations", "reference_programs", "upcoming_programs",
            "program_discovery_summary", "patent_recommendations", "patent_review_summary",
        )})


class RecommendationCompletionView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, rec_id):
        # Query is constrained to the authenticated owner even for malformed PATCH bodies.
        from django.shortcuts import get_object_or_404
        get_object_or_404(ActionRecommendation, pk=rec_id, report__idea_version__idea__user_id=request.user.pk)
        body = strict_body(request.data, {"is_completed"}, required={"is_completed"})
        row = set_task_completion(rec_id, requester_id=request.user.pk, is_completed=body["is_completed"])
        return Response(serialize_task(row))


class TrackBProgramDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, report_id, program_id):
        payload = result_payload(owned_report(report_id, request.user.pk))
        detail = selected_program_detail(payload["result"], program_id) if payload["result_available"] else None
        if detail is None:
            raise Http404
        return Response({
            "report_id": report_id, "result_is_current": payload["result_is_current"], **detail,
            "detail_note": "저장 당시 결과예요. 현재 접수 여부와 조건은 공식 원문을 확인해 주세요.",
        })
