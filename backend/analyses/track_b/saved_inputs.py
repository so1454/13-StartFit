"""Read SCRUM-51 version snapshots into private Track B inputs; never read live profile facts."""
from copy import deepcopy

from .contracts import FIELDS, IDEA_FIELDS, IDENTITY, require, validate_handoff

BOOL_FIELDS = ("has_mvp", "has_funding_need")
CONTEXT_FIELDS = ("startup_stage", "business_region", "founded_on", "team_size")
ALIASES = {"funding.estimated_cost": "funding.expected_cost"}
QUALIFICATION_FIELDS = {"industry", *CONTEXT_FIELDS}


def _envelope(item):
    require(isinstance(item, dict) and set(item) <= {"answer_status", "value", "selected_option"}
            and "answer_status" in item and "value" in item, "SAVED_RESPONSE")
    return {"answer_status": item["answer_status"], "value": deepcopy(item["value"])}


def adapt_saved_version(version, handoff):
    validate_handoff(handoff)
    require(handoff["schema_version"] == "1.1", "REPORT_REANALYSIS_REQUIRED")
    identity = {"idea_id": version.idea_id, "idea_version_id": version.pk, "version_no": version.version_no}
    for key in IDENTITY:
        require(identity[key] == handoff[key], "VERSION_MISMATCH")
    idea = {}
    for key in IDEA_FIELDS:
        # Title is shared metadata; use the report's historical title snapshot.
        value = handoff["idea"]["title"] if key == "title" else getattr(version, key)
        if key in {"core_technology", "revenue_model"}:
            value = value.strip() or None if isinstance(value, str) else None
        idea[key] = value
        require(type(value) is type(handoff["idea"][key]) and value == handoff["idea"][key],
                "IDEA_SNAPSHOT_MISMATCH")
    source = version.supplemental_inputs
    context = version.applicant_context
    require(isinstance(source, dict) and isinstance(context, dict), "SAVED_INPUT")
    raw = source.get("responses", {})
    require(isinstance(raw, dict), "SAVED_RESPONSE")
    for key in CONTEXT_FIELDS:
        require(context.get(key) == handoff["applicant_context"].get(key), "APPLICANT_SNAPSHOT_MISMATCH")

    allowed = {*BOOL_FIELDS, "program_opt_in", *(f"{group}.{name}" for group, fields in FIELDS.items() for name in fields)}
    extra, mapping, normalized = {}, {}, {}
    for path, item in raw.items():
        canonical = ALIASES.get(path, path)
        if canonical not in allowed:
            continue
        response = _envelope(item)
        require(canonical not in normalized or normalized[canonical] == response, "ANSWER_ALIAS_CONFLICT")
        normalized[canonical] = response
        mapping.setdefault(canonical, []).append({"stored_path": path, "selected_option": item.get("selected_option")})
    for path, item in normalized.items():
        if "." in path:
            group, name = path.split(".", 1)
            extra.setdefault(group, {})[name] = item
        else:
            extra[path] = item
    confirmed = source.get("confirmed_fields", [])
    require(isinstance(confirmed, list) and all(isinstance(key, str) for key in confirmed), "CONFIRMED_FIELDS")
    extra["confirmed_fields"] = [key for key in confirmed if key in IDEA_FIELDS]

    facts, consumed_qualification = {}, set()
    for key in QUALIFICATION_FIELDS | {
        path.removeprefix("applicant_context.") for path in raw
        if isinstance(path, str) and path.startswith("applicant_context.requirement_")
    }:
        path = "applicant_context." + key
        if path in raw:
            item = _envelope(raw[path])
            require(item["answer_status"] in {"ANSWERED", "NONE", "UNKNOWN", "UNANSWERED"}, "SAVED_RESPONSE")
            if key in CONTEXT_FIELDS and item["answer_status"] == "ANSWERED":
                require(item["value"] == context.get(key), "APPLICANT_RESPONSE_MISMATCH")
            if key in CONTEXT_FIELDS and item["answer_status"] != "ANSWERED":
                require(context.get(key) is None, "APPLICANT_RESPONSE_MISMATCH")
            facts[key] = item
            consumed_qualification.add(path)
        elif key in CONTEXT_FIELDS:
            value = context.get(key)
            facts[key] = {"answer_status": "ANSWERED" if value is not None else "UNANSWERED", "value": value}
    unmapped = sum(ALIASES.get(path, path) not in allowed and path not in consumed_qualification for path in raw)
    return (
        {**identity, "idea": idea, "supplemental_inputs": extra},
        {**identity, "facts": facts},
        {"response_mapping": mapping, "unmapped_response_count": unmapped,
         "profile_source": "IdeaVersion.applicant_context"},
    )
