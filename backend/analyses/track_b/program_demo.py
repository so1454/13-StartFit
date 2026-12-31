"""Fictional recommendation preview. No database, environment file or external calls."""
from datetime import datetime
import json
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from analyses.track_b.programs import KST, program_fingerprint
from analyses.track_b.recommendations import build_recommendations
from analyses.track_b.risks import TITLES


def main():
    identity = {"idea_id": 12, "idea_version_id": 21, "version_no": 1}
    risk_result = {
        **identity, "component_status": {"risk_diagnosis": "COMPLETED"}, "input_fingerprint": "fictional-preview",
        "risk_assessments": [
            {"risk_type": code, "status": "CONFIRMED_GAP" if code == "FUNDING_GAP" else "NO_GAP_FOUND",
             "severity": "HIGH" if code == "FUNDING_GAP" else None, "evidence_fact": "개발용 가상 진단 입력"}
            for code in TITLES
        ],
    }
    programs = []
    for pk in range(1, 5):
        programs.append({
            "id": pk, "source_name": "KSTARTUP", "external_id": f"DEV-{pk}",
            "title": "가상 AI 시제품 검증", "category": "FUNDING", "target_stage": "PRE_STARTUP",
            "start_date": "2026-12-01", "end_date": "2026-12-31", "always_open": False,
            "recruiting": "Y", "period_valid": True, "eligibility_text": "가상 예비창업자 대상",
            "description": "AI 시제품 검증 비용", "hashtags": ["AI"],
            "source_url": "https://example.com/fictional-only", "collected_at": "2026-12-18T09:00:00+09:00",
        })
    programs[1]["eligibility_text"] = "가상 초기창업자 대상"
    programs[3]["end_date"] = "2026-12-17"
    reviews = {}
    for p in (programs[0], programs[1]):
        reviews[p["id"]] = {
            "content_fingerprint": program_fingerprint(p), "status": "COMPLETE",
            "scope_quote": p["eligibility_text"], "conditions": [{
                "field": "startup_stage", "op": "EQ", "value": "PRE_STARTUP" if p["id"] == 1 else "EARLY",
                "label": "창업 단계", "evidence_quote": p["eligibility_text"],
            }],
        }
    result = build_recommendations(
        risk_result, {**identity, "facts": {"startup_stage": {"answer_status": "ANSWERED", "value": "PRE_STARTUP"}}},
        programs, condition_reviews=reviews, programs_requested=True, idea_text="AI 시제품 검증",
        now=datetime(2026, 12, 18, 12, tzinfo=KST),
    )
    print("모든 공고·신청자·진단은 개발용 가상 자료입니다. 실제 적격 추천·신청 결과가 아닙니다.")
    print(json.dumps({
        "checks": [{"external_id": p["external_id"], "status": p["eligibility_status"]} for p in result["program_checks"]],
        "ranked_count": len(result["program_recommendations"]),
        "tasks": [{"rank": t["priority_rank"], "title": t["title"], "prerequisites": t["prerequisites"]}
                  for t in result["recommendations"]],
        "component_status": result["component_status"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
