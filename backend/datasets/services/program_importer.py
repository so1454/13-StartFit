"""수집 스냅샷을 원자적으로 적재한다. 목록에서 빠진 공고는 변경하지 않는다."""
from copy import deepcopy
from dataclasses import dataclass
from datetime import date
import json
import os
from pathlib import Path
from urllib.parse import unquote

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from datasets.models import SupportProgram
from .kstartup_normalizer import normalize_record, RecordError
from .kstartup_client import ANNOUNCEMENTS_URL

MAX_BUNDLE_BYTES = 64 * 1024 * 1024


class ProgramImportError(ValueError):
    pass


@dataclass
class ImportResult:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    stale: int = 0
    embeddings_invalidated: int = 0
    partial: bool = False


def _reject_constant(value):
    raise ValueError("Non-finite JSON number")


def read_program_bundle(path):
    try:
        path = Path(path)
        if path.stat().st_size > MAX_BUNDLE_BYTES:
            raise ProgramImportError("수집 파일이 64MB를 초과합니다. 작은 스냅샷으로 나눠주세요.")
        text = path.read_text(encoding="utf-8-sig")
        key = os.getenv("DATA_GO_KR_API_KEY", "").strip()
        if key and any(secret in text for secret in {key, unquote(key)}):
            raise ProgramImportError("인증정보가 포함된 수집 파일은 적재하지 않습니다.")
        payload = json.loads(text, parse_constant=_reject_constant)
    except (OSError, UnicodeError, ValueError) as exc:
        if isinstance(exc, ProgramImportError):
            raise
        raise ProgramImportError("UTF-8 수집 JSON을 읽을 수 없습니다.") from None
    return validate_program_bundle(payload)


def validate_program_bundle(payload):
    if (
        not isinstance(payload, dict) or payload.get("bundle_version") != "1"
        or payload.get("source_name") != "KSTARTUP"
        or payload.get("endpoint") != ANNOUNCEMENTS_URL
        or not isinstance(payload.get("programs"), list)
    ):
        raise ProgramImportError("지원하지 않는 지원사업 수집 스냅샷입니다.")
    try:
        stamp = parse_datetime(payload.get("collected_at", ""))
        as_of = date.fromisoformat(payload.get("as_of", ""))
        if stamp is None or timezone.is_naive(stamp):
            raise ValueError
        counts = payload["counts"]
        for key in ("received", "normalized", "rejected", "duplicates"):
            if type(counts[key]) is not int or counts[key] < 0:
                raise ValueError
        if (
            counts["normalized"] != len(payload["programs"])
            or counts["received"] != counts["normalized"] + counts["rejected"] + counts["duplicates"]
            or not isinstance(payload["collection"], dict)
            or payload["collection"].get("is_complete") not in (True, False, None)
        ):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise ProgramImportError("수집 시각·기준일·건수·완전성 정보를 확인해주세요.") from None
    prepared, seen = [], set()
    for index, entry in enumerate(payload["programs"]):
        try:
            if not isinstance(entry, dict) or not isinstance(entry.get("source_payload"), dict):
                raise ValueError
            if entry.get("source_name") != "KSTARTUP":
                raise ValueError
            # 공고 원천 필드를 재정제하여 임의로 바뀐 분류/상태를 신뢰하지 않는다.
            normalized = normalize_record(entry["source_payload"], stamp.isoformat(), as_of)
            if (
                entry.get("external_id") != normalized["external_id"]
                or entry.get("title") != normalized["title"]
                or parse_datetime(entry.get("collected_at", "")) != stamp
                or normalized["external_id"] in seen
            ):
                raise ValueError
            fields = {
                key: normalized[key] for key in (
                    "source_name", "external_id", "title", "organization_name",
                    "program_category", "target_stage", "eligibility_summary",
                    "is_always_open", "detail_url", "hashtags",
                )
            }
            for key in ("apply_start_date", "apply_end_date"):
                fields[key] = date.fromisoformat(normalized[key]) if normalized[key] else None
            notes = normalized["needs_review"]
            fields["source_payload"] = {
                "raw": normalized["source_payload"],
                "normalization": {
                    "description": normalized["description"],
                    "support_summary": normalized["support_summary"],
                    "guidance_url": normalized["guidance_url"],
                    "application_url": normalized["application_url"],
                    "recruiting_flag": normalized["recruiting_flag"],
                    "needs_review": notes,
                    "period_valid": not any(note in notes for note in (
                        "start_date_invalid", "end_date_invalid", "date_range_invalid",
                    )),
                },
            }
            fields["collected_at"] = stamp
            SupportProgram(**fields).full_clean(validate_unique=False, validate_constraints=False)
        except (ValueError, TypeError, ValidationError, RecordError):
            raise ProgramImportError(f"공고 {index + 1}번째 항목의 원천 ID·내용·시각·필드 형식이 올바르지 않습니다.") from None
        seen.add(normalized["external_id"])
        prepared.append(fields)
    partial = payload["collection"].get("is_complete") is not True
    return prepared, partial


def embedding_content(program_fields):
    metadata = program_fields["source_payload"].get("normalization", {})
    return (
        program_fields["title"], program_fields["program_category"],
        program_fields["eligibility_summary"], tuple(program_fields["hashtags"]),
        metadata.get("description", ""), metadata.get("support_summary", ""),
    )


def import_programs(prepared, partial=False, dry_run=False):
    result = ImportResult(partial=partial)
    with transaction.atomic():
        existing = {
            obj.external_id: obj
            for obj in SupportProgram.objects.select_for_update().filter(
                source_name="KSTARTUP", external_id__in=[item["external_id"] for item in prepared],
            )
        }
        for incoming in prepared:
            fields = deepcopy(incoming)
            current = existing.get(fields["external_id"])
            if current is None:
                result.created += 1
                if not dry_run:
                    SupportProgram.objects.create(**fields)
                continue
            if fields["collected_at"] < current.collected_at:
                result.stale += 1
                continue
            same_content = embedding_content(
                {name: getattr(current, name) for name in fields}
            ) == embedding_content(fields)
            if same_content and "embedding" in current.normalization:
                fields["source_payload"]["normalization"]["embedding"] = deepcopy(
                    current.normalization["embedding"]
                )
            from .program_sources import valid_source
            enrichment = current.source_payload.get("eligibility_source")
            if valid_source(fields, enrichment):
                fields["source_payload"]["eligibility_source"] = deepcopy(enrichment)
            changed = any(
                getattr(current, name) != value for name, value in fields.items()
                if name != "collected_at"
            )
            if current.collected_at == fields["collected_at"] and changed:
                raise ProgramImportError("같은 수집 시각에 내용이 다른 공고가 있습니다. 새로 수집한 스냅샷을 사용해주세요.")
            result.updated += int(changed)
            result.unchanged += int(not changed)
            invalidates = current.embedding_vector is not None and not same_content
            if invalidates:
                result.embeddings_invalidated += 1
            if not dry_run:
                for name, value in fields.items():
                    setattr(current, name, value)
                update_fields = list(fields)
                if invalidates:
                    current.embedding_vector = None
                    update_fields.append("embedding_vector")
                current.save(update_fields=update_fields)
    return result
