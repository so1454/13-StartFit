"""Atomic Track B snapshots and task progress. No network or final evaluation."""
from copy import deepcopy
from hashlib import sha256
import json

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import APIException

from analyses.models import AnalysisReport
from datasets.models import SupportProgram
from .contracts import IDEA_FIELDS, IDENTITY, json_safe, require
from .models import ActionRecommendation, IdeaRiskGap
from .risks import TITLES
from .program_discovery import PROGRAM_DISCOVERY_VERSION
from .service import calculate_saved_report
from .patents import PATENT_PLAN_VERSION, bind_reviews_to_patents, build_patent_plan, patent_records


class TrackBConflict(APIException):
    status_code = 409
    default_detail = "최종 보고서는 새 분석으로 갱신해주세요."
    default_code = "track_b_conflict"


def digest(value):
    json_safe(value)
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()


def identity(report):
    version = report.idea_version
    return dict(zip(IDENTITY, (version.idea_id, version.pk, version.version_no)))


def source_fingerprint(report):
    version = report.idea_version
    return digest({
        "track_a": report.track_a_handoff,
        "version": {key: getattr(version, key) for key in IDEA_FIELDS if key != "title"},
        "supplemental_inputs": version.supplemental_inputs,
        "applicant_context": version.applicant_context,
    })


def owned_report(report_id, requester_id, *, lock=False):
    query = AnalysisReport.objects
    if lock:
        query = query.select_for_update()
    return get_object_or_404(
        query.select_related("idea_version__idea"),
        pk=report_id, idea_version__idea__user_id=requester_id,
    )


def result_available(report):
    result = report.track_b_result
    return (isinstance(result, dict) and result.get("storage_version") == 1
            and all(result.get(key) == value for key, value in identity(report).items()))


def result_current(report):
    return (result_available(report) and report.track_b_status == "COMPLETED"
            and report.track_b_result.get("source_fingerprint") == source_fingerprint(report))


def task_fingerprint(task):
    content = {key: task[key] for key in (
        "action_type", "title", "description", "completion_conditions",
        "support_program_id", "patent_id",
    )}
    if task["patent_id"] is not None:
        content["patent_evidence_fingerprint"] = task["patent_evidence_fingerprint"]
    return digest(content)


def _validate_result(report, result):
    json_safe(result)
    require(all(type(result.get(k)) is int and result[k] == v for k, v in identity(report).items()), "RESULT_VERSION")
    assessments = result["risk_assessments"]
    require(len(assessments) == 5 and {r["risk_type"] for r in assessments} == set(TITLES), "RESULT_RISKS")
    for risk in assessments:
        require(risk["status"] in {"CONFIRMED_GAP", "NO_GAP_FOUND", "NEEDS_REVIEW"}, "RESULT_RISK_STATUS")
        require((risk["status"] == "CONFIRMED_GAP" and risk["severity"] in IdeaRiskGap.Severity.values)
                or (risk["status"] != "CONFIRMED_GAP" and risk["severity"] is None), "RESULT_SEVERITY")
    confirmed = {r["risk_type"]: r for r in assessments if r["status"] == "CONFIRMED_GAP"}
    gaps = result["risk_gaps"]
    require(len(gaps) == len(confirmed) and {r["risk_type"] for r in gaps} == set(confirmed), "RESULT_GAPS")
    require(all(r["severity"] == confirmed[r["risk_type"]]["severity"] for r in gaps), "RESULT_GAP_SEVERITY")
    programs = {p["support_program_id"]: p for p in result["program_recommendations"]}
    require(len(programs) == len(result["program_recommendations"]), "RESULT_PROGRAM_DUPLICATE")
    for program_id, snapshot in programs.items():
        check = next((p for p in result["program_checks"] if p["support_program_id"] == program_id), None)
        require(type(program_id) is int and result.get("program_discovery_version") == PROGRAM_DISCOVERY_VERSION
                and snapshot.get("recommendation_status") == "RECOMMENDED"
                and snapshot["eligibility_status"] in {"MATCHED", "NEEDS_REVIEW"}
                and snapshot["application_status"] in {"OPEN", "UNKNOWN"}
                and check is not None and all(snapshot.get(key) == check.get(key) for key in (
                    "content_fingerprint", "eligibility_status", "application_status", "source_name", "external_id"
                )) and check.get("discovery_status") == "RECOMMENDED", "RESULT_PROGRAM")
        require(SupportProgram.objects.filter(
            pk=program_id, source_name=snapshot["source_name"], external_id=snapshot["external_id"]
        ).exists(), "RESULT_PROGRAM_SOURCE")
    records = patent_records(report.track_a_handoff)
    bound = bind_reviews_to_patents(report.track_a_handoff, result.get("patent_relevance"), records)
    require(bound == result.get("patent_relevance"), "RESULT_PATENT_REVIEW_SOURCE")
    plan = build_patent_plan(report.track_a_handoff, result, records)
    for key in ("patent_plan_version", "patent_checks", "patent_recommendations", "patent_review_summary"):
        require(result.get(key) == plan[key], "RESULT_PATENT_SOURCE")
    expected_patent_tasks = {t["task_key"]: t for t in plan["tasks"]}
    tasks = result["recommendations"]
    linked_tasks = [t for t in tasks if t["patent_id"] is not None]
    require(len(linked_tasks) == len(expected_patent_tasks)
            and {t["task_key"] for t in linked_tasks} == set(expected_patent_tasks), "RESULT_PATENT_TASKS")
    require(len({t["task_key"] for t in tasks}) == len(tasks), "RESULT_TASK_DUPLICATE")
    for task in tasks:
        require(task["risk_type"] is None or task["risk_type"] in confirmed, "RESULT_TASK_RISK")
        require(task["support_program_id"] is None or task["support_program_id"] in programs, "RESULT_TASK_PROGRAM")
        if task["patent_id"] is not None:
            expected = expected_patent_tasks.get(task["task_key"])
            require(expected is not None and all(task.get(k) == v for k, v in expected.items()), "RESULT_PATENT_TASK")
        require(task["action_type"] in ActionRecommendation.ActionType.values, "RESULT_ACTION_TYPE")
        score = task["relevance_score"]
        require(score is None or (type(score) in {int, float} and 0 <= score <= 1), "RESULT_TASK_SCORE")
        require(isinstance(task["task_key"], str) and 0 < len(task["task_key"]) <= 250, "RESULT_TASK_KEY")
        require(isinstance(task["title"], str) and 0 < len(task["title"]) <= 250, "RESULT_TASK_TITLE")
    return programs


def _persist(report, result, *, programs_requested, stamp):
    program_snapshots = _validate_result(report, result)
    risks = {}
    for row in result["risk_gaps"]:
        values = {k: row[k] for k in ("severity", "title", "evidence_fact", "hypothesis_detail", "priority_rank")}
        risk, _ = IdeaRiskGap.objects.update_or_create(report=report, risk_type=row["risk_type"], defaults=values)
        risks[row["risk_type"]] = risk
    # Retain task revisions and checkboxes; activate only the current calculation.
    ActionRecommendation.objects.filter(report=report).update(is_active=False)
    for task in result["recommendations"]:
        details = deepcopy(task)
        details["support_program_snapshot"] = deepcopy(program_snapshots.get(task["support_program_id"]))
        for key in ("is_completed", "completed_at"):
            details.pop(key, None)
        values = {k: task[k] for k in (
            "action_type", "title", "description", "match_reason", "relevance_score", "priority_rank",
        )}
        values.update(risk_gap=risks.get(task["risk_type"]), support_program_id=task["support_program_id"],
                      patent_id=task["patent_id"], details=details, is_active=True)
        row, created = ActionRecommendation.objects.get_or_create(
            report=report, task_key=task["task_key"], task_fingerprint=task_fingerprint(task), defaults=values,
        )
        if not created:
            for key, value in values.items():
                setattr(row, key, value)
            row.save(update_fields=list(values))
    IdeaRiskGap.objects.filter(report=report).exclude(risk_type__in=risks).delete()
    snapshot = deepcopy(result)
    # Pure-engine scope notes are superseded by this storage layer's actual state.
    snapshot["analysis_limitations"] = [text for text in snapshot["analysis_limitations"] if text not in {
        "이 결과는 리스크 진단 단계이며 자격·맞춤 추천·종합 평가·보고서 저장은 실행하지 않았어요.",
        "과제 완료 상태·권한·보고서 저장 API는 실행하지 않았고 실제 신청을 대신하지 않아요.",
        "일반 과제는 적합도 수치를 만들지 않아 relevance_score가 null이에요. 기존 DB 저장 계약과 별도예요.",
    }]
    snapshot["analysis_limitations"] += [
        "일반 과제의 relevance_score는 null이며, 완료 체크는 사용자가 기록한 실행 상태예요.",
        "Track B 결과를 저장했으며 최종 평가·전체 보고서와 화면 통합은 별도 단계예요.",
    ]
    snapshot.update(storage_version=1, persisted_at=stamp.isoformat(), source_fingerprint=source_fingerprint(report),
                    request_options={"programs_requested": programs_requested})
    snapshot["component_status"]["persistence"] = "COMPLETED"
    snapshot["source_report"]["track_b_status"] = "COMPLETED"
    report.track_b_result = snapshot
    report.track_b_status = "COMPLETED"
    report.save(update_fields=["track_b_result", "track_b_status"])


def _store_locked(report_id, requester_id, force_refresh, programs_requested, patent_relevance):
    with transaction.atomic():
        report = owned_report(report_id, requester_id, lock=True)
        available = result_available(report)
        if report.status not in {"TRACK_A_COMPLETED", "COMPLETED"}:
            raise TrackBConflict("Track A 분석이 완료된 후 실행해주세요.")
        incoming_reviews = None
        if patent_relevance is not None:
            incoming_reviews = bind_reviews_to_patents(
                report.track_a_handoff, patent_relevance, patent_records(report.track_a_handoff))
        same_reviews = incoming_reviews is None or (
            available and incoming_reviews == report.track_b_result.get("patent_relevance"))
        supports_patents = report.status == "COMPLETED" or (
            available and report.track_b_result.get("patent_plan_version") == PATENT_PLAN_VERSION)
        supports_discovery = report.status == "COMPLETED" or (
            available and report.track_b_result.get("program_discovery_version") == PROGRAM_DISCOVERY_VERSION)
        same_choice = programs_requested is None or (
            available and report.track_b_result["request_options"]["programs_requested"] == programs_requested)
        if not force_refresh and same_choice and same_reviews and supports_patents and supports_discovery and result_current(report):
            return report, True
        if report.status == "COMPLETED":
            raise TrackBConflict()
        if report.status != "TRACK_A_COMPLETED":
            raise TrackBConflict("Track A 분석이 완료된 후 실행해주세요.")
        if report.track_b_status == "PENDING" and not force_refresh:
            raise TrackBConflict("Track B가 실행 중이에요. 상태를 확인한 뒤 다시 시도해주세요.")
        if available and programs_requested is None:
            programs_requested = report.track_b_result["request_options"]["programs_requested"]
        if incoming_reviews is not None:
            patent_relevance = incoming_reviews
        elif result_current(report):
            # Reuse reviewed evidence only for the unchanged report source and version.
            patent_relevance = report.track_b_result.get("patent_relevance")
        report.track_b_status = "PENDING"
        report.save(update_fields=["track_b_status"])
        stamp = timezone.now()
        result = calculate_saved_report(report, requester_id=requester_id,
                                        programs_requested=programs_requested, patent_relevance=patent_relevance, now=stamp)
        _persist(report, result, programs_requested=programs_requested, stamp=stamp)
        return report, False


def store_saved_report(report_id, *, requester_id, force_refresh=False, programs_requested=None, patent_relevance=None):
    require(type(requester_id) is int and requester_id > 0, "REQUESTER")
    require(type(force_refresh) is bool, "FORCE_REFRESH")
    require(programs_requested is None or type(programs_requested) is bool, "PROGRAM_CHOICE")
    try:
        return _store_locked(report_id, requester_id, force_refresh, programs_requested, patent_relevance)
    except TrackBConflict:
        raise
    except Exception:
        # The main transaction rolled back. Never replace a successful snapshot on refresh failure.
        AnalysisReport.objects.filter(
            pk=report_id, idea_version__idea__user_id=requester_id, status="TRACK_A_COMPLETED",
            track_b_status__in=["NOT_STARTED", "FAILED"], track_b_result={},
        ).update(track_b_status="FAILED")
        raise


def set_task_completion(rec_id, *, requester_id, is_completed):
    require(type(is_completed) is bool, "COMPLETION_BOOL")
    with transaction.atomic():
        # Both refresh and checkbox updates acquire the report lock first.
        report_id = get_object_or_404(
            ActionRecommendation.objects.filter(report__idea_version__idea__user_id=requester_id),
            pk=rec_id,
        ).report_id
        owned_report(report_id, requester_id, lock=True)
        row = get_object_or_404(ActionRecommendation.objects.select_for_update(), pk=rec_id, report_id=report_id)
        if not row.is_active:
            raise TrackBConflict("이전 과제예요. 현재 추천 목록에서 실행 상태를 기록해주세요.")
        if row.is_completed != is_completed:
            row.is_completed = is_completed
            row.completed_at = timezone.now() if is_completed else None
            row.save(update_fields=["is_completed", "completed_at"])
        return row
