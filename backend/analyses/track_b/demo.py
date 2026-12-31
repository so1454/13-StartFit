"""Run the existing fictional handoff through the private risk engine, without Django."""
from datetime import datetime
import json
from pathlib import Path
import sys

BACKEND = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):
    sys.path.insert(0, str(BACKEND))

from analyses.track_b.contracts import IDEA_FIELDS, IDENTITY
from analyses.track_b.risks import diagnose_risks


def main():
    track = json.loads((BACKEND.parent / "docs/source/track-a-handoff.example.json").read_text(encoding="utf-8"))
    inputs = {
        **{key: track[key] for key in IDENTITY},
        "idea": {key: track["idea"][key] for key in IDEA_FIELDS},
        "supplemental_inputs": {},
    }
    result = diagnose_risks(track, inputs, generated_at=datetime.fromisoformat(track["generated_at"]))
    print("개발용 가상 자료의 진단 예시입니다. 실제 사용자 평가·최종 보고서가 아닙니다.")
    print(json.dumps({
        "component_status": result["component_status"],
        "risks": [
            {"risk_type": row["risk_type"], "status": row["status"], "severity": row["severity"]}
            for row in result["risk_assessments"]
        ],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
