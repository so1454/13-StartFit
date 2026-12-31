"""Owner-checked, read-only calculation from a saved Track A 1.1 report."""
from rest_framework.exceptions import PermissionDenied, ValidationError

from ideas.validators import validate_stored_choices
from .contracts import RiskInputError, require
from .program_data import program_snapshot
from .patents import attach_patent_tasks, bind_reviews_to_patents, patent_records
from .programs import aware_time
from .recommendations import build_recommendations
from .risks import diagnose_risks
from .saved_inputs import adapt_saved_version


def calculate_saved_report(report, *, requester_id, programs_requested=None,
                           condition_reviews=None, patent_relevance=None,
                           program_snapshots=None, now=None, limit=5):
    version = report.idea_version
    if type(requester_id) is not int or requester_id < 1 or version.idea.user_id != requester_id:
        raise PermissionDenied("본인 보고서만 계산할 수 있습니다.")
    require(report.status in {"TRACK_A_COMPLETED", "COMPLETED"}, "TRACK_A_NOT_READY")
    require(programs_requested is None or type(programs_requested) is bool, "PROGRAM_CHOICE")
    try:
        validate_stored_choices(version)
    except ValidationError:
        raise RiskInputError("SAVED_INPUT_REQUIRES_CONFIRMATION") from None
    inputs, applicant, provenance = adapt_saved_version(version, report.track_a_handoff)
    stamp = aware_time(now)
    records = patent_records(report.track_a_handoff)
    bound_reviews = bind_reviews_to_patents(report.track_a_handoff, patent_relevance, records)
    risks = diagnose_risks(report.track_a_handoff, inputs, patent_relevance=bound_reviews, generated_at=stamp)
    if programs_requested is None:
        choice = risks["support_program_offer"]["selected"]
        programs_requested = choice if type(choice) is bool else any(
            item["risk_type"] == "FUNDING_GAP" and item["status"] == "CONFIRMED_GAP"
            for item in risks["risk_assessments"]
        )
    if program_snapshots is None:
        if programs_requested:
            from datasets.models import SupportProgram
            program_snapshots = [program_snapshot(p) for p in SupportProgram.objects.order_by("source_name", "external_id")]
        else:
            program_snapshots = []
    raw_embedding = report.track_a_handoff["idea_embedding"]
    embedding = {**raw_embedding, "current": True} if raw_embedding else None
    idea_text = "\n".join(inputs["idea"][key] for key in (
        "title", "problem_statement", "solution_summary", "target_customer", "core_technology",
    ) if inputs["idea"][key])
    resources = build_recommendations(
        risks, applicant, program_snapshots, programs_requested=programs_requested,
        idea_text=idea_text, condition_reviews=condition_reviews, idea_embedding=embedding,
        now=stamp, limit=limit,
    )
    result = {
        **risks, "program_checks": resources["program_checks"],
        **{key: resources[key] for key in ("program_discovery_version", "program_discovery_summary",
                                         "reference_programs", "upcoming_programs")},
        "condition_parsing": resources["condition_parsing"],
        "program_recommendations": resources["program_recommendations"],
        "unranked_programs": resources["unranked_programs"], "recommendations": resources["recommendations"],
        "applicant_snapshot": resources["applicant_snapshot"],
        "component_status": {**risks["component_status"], **resources["component_status"]},
        "source_report": {"id": report.pk, "status": report.status, "track_b_status": report.track_b_status},
        "saved_input_adapter": provenance, "recommendation_fingerprint": resources["input_fingerprint"],
        "analysis_limitations": list(dict.fromkeys(risks["analysis_limitations"] + resources["analysis_limitations"])),
    }
    if provenance["unmapped_response_count"]:
        result["analysis_limitations"].append("아직 진단 항목에 대응하지 않은 보완 답변이 있어요. 원본 저장값은 유지했어요.")
    return attach_patent_tasks(result, report.track_a_handoff, records, now=stamp)
