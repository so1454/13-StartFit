"""Portable public notices and existing vectors; never import database identities or accounts."""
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
from .program_embeddings import has_current_embedding
from .program_importer import MAX_BUNDLE_BYTES, ProgramImportError, _reject_constant
from .program_sources import valid_source

VERSION = "support-programs-v1"
FIELDS = (
    "source_name", "external_id", "title", "organization_name", "program_category",
    "target_stage", "eligibility_summary", "apply_start_date", "apply_end_date",
    "is_always_open", "detail_url", "hashtags", "source_payload", "collected_at",
    "embedding_vector",
)


@dataclass
class BundleResult:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    stale: int = 0
    embeddings_restored: int = 0


def _timestamp(value):
    stamp = parse_datetime(value) if isinstance(value, str) else None
    if stamp is None or timezone.is_naive(stamp):
        raise ValueError("Expected a timezone-aware timestamp")
    return stamp


def read_program_export(path):
    try:
        path = Path(path)
        if path.stat().st_size > MAX_BUNDLE_BYTES:
            raise ValueError("Bundle too large")
        text = path.read_text(encoding="utf-8-sig")
        for name in ("DATA_GO_KR_API_KEY", "GMS_API_KEY"):
            key = os.getenv(name, "").strip()
            if key and any(value in text for value in {key, unquote(key)}):
                raise ValueError("Credentials in bundle")
        payload = json.loads(text, parse_constant=_reject_constant)
        if (not isinstance(payload, dict)
                or set(payload) != {"bundle_version", "source_name", "exported_at", "programs"}
                or payload["bundle_version"] != VERSION or payload["source_name"] != "KSTARTUP"
                or not isinstance(payload["programs"], list) or not payload["programs"]):
            raise ValueError("Unsupported bundle")
        _timestamp(payload["exported_at"])
    except (OSError, UnicodeError, TypeError, ValueError):
        raise ProgramImportError("공개 공고 번들의 형식·버전·인증정보 포함 여부를 확인해주세요.") from None
    programs, seen = [], set()
    for index, row in enumerate(payload["programs"], 1):
        try:
            if not isinstance(row, dict) or set(row) != set(FIELDS) or row["source_name"] != "KSTARTUP":
                raise ValueError
            values = deepcopy(row)
            values["collected_at"] = _timestamp(values["collected_at"])
            for key in ("apply_start_date", "apply_end_date"):
                values[key] = date.fromisoformat(values[key]) if values[key] is not None else None
            if type(values["is_always_open"]) is not bool:
                raise ValueError
            if (not isinstance(values["hashtags"], list)
                    or any(not isinstance(tag, str) for tag in values["hashtags"])):
                raise ValueError
            source = values["source_payload"]
            if (not isinstance(source, dict) or set(source) - {"raw", "normalization", "eligibility_source"}
                    or not isinstance(source.get("raw"), dict)
                    or not isinstance(source.get("normalization"), dict)):
                raise ValueError
            program = SupportProgram(**values)
            program.full_clean(validate_unique=False, validate_constraints=False)
            identity = (program.source_name, program.external_id)
            if identity in seen or not has_current_embedding(program):
                raise ValueError
            meta = program.normalization["embedding"]
            _timestamp(meta.get("generated_at"))
            enrichment = source.get("eligibility_source")
            if enrichment is not None:
                if not isinstance(enrichment, dict):
                    raise ValueError
                if enrichment.get("status") in {"PARTIAL", "SECTIONS_FOUND"} and not valid_source(program, enrichment):
                    raise ValueError
        except (KeyError, TypeError, ValueError, OverflowError, ValidationError):
            raise ProgramImportError(f"공고 {index}번째 항목의 공개 필드·원문/벡터 해시·512차원·출처를 확인해주세요.") from None
        seen.add(identity)
        programs.append(program)
    return programs


def _values(program):
    return {name: deepcopy(getattr(program, name)) for name in FIELDS}


def _public_content(program):
    values = _values(program)
    values.pop("embedding_vector")
    values.pop("collected_at")
    values["source_payload"].pop("eligibility_source", None)
    values["source_payload"].get("normalization", {}).pop("embedding", None)
    return values


def _best_source(program, candidates):
    valid = [source for source in candidates if valid_source(program, source)]
    return max(valid, key=lambda source: _timestamp(source["retrieved_at"])) if valid else None


def _with_embedding(program, embedded):
    values = _values(program)
    values["embedding_vector"] = deepcopy(embedded.embedding_vector)
    values["source_payload"].setdefault("normalization", {})["embedding"] = deepcopy(
        embedded.normalization["embedding"]
    )
    return SupportProgram(**values)


def import_program_export(programs, *, dry_run=False):
    result = BundleResult()
    with transaction.atomic():
        for incoming in programs:
            current = SupportProgram.objects.select_for_update().filter(
                source_name=incoming.source_name, external_id=incoming.external_id,
            ).first()
            if current is None:
                result.created += 1
                result.embeddings_restored += 1
                if not dry_run:
                    SupportProgram.objects.create(**_values(incoming))
                continue
            old = _values(current)
            same = _public_content(current) == _public_content(incoming)
            older = incoming.collected_at < current.collected_at
            if not same and incoming.collected_at == current.collected_at:
                raise ProgramImportError("같은 수집 시각에 공개 내용이 다른 공고가 있어 번들 전체를 취소했습니다.")
            if older:
                result.stale += 1
            elif incoming.collected_at > current.collected_at:
                for name, value in _values(incoming).items():
                    setattr(current, name, value)
            # Preserve an existing valid vector, even when observation dates change.
            old_program = SupportProgram(**old)
            if has_current_embedding(old_program) and has_current_embedding(_with_embedding(current, old_program)):
                current.embedding_vector = old["embedding_vector"]
                current.source_payload.setdefault("normalization", {})["embedding"] = deepcopy(old_program.normalization["embedding"])
            elif has_current_embedding(_with_embedding(current, incoming)):
                current.embedding_vector = deepcopy(incoming.embedding_vector)
                current.source_payload.setdefault("normalization", {})["embedding"] = deepcopy(incoming.normalization["embedding"])
                result.embeddings_restored += 1
            source = _best_source(current, [old["source_payload"].get("eligibility_source"),
                                            incoming.source_payload.get("eligibility_source")])
            if source:
                current.source_payload["eligibility_source"] = deepcopy(source)
            changed = any(getattr(current, key) != value for key, value in old.items())
            if not older:
                result.updated += int(changed)
                result.unchanged += int(not changed)
            if changed and not dry_run:
                current.save(update_fields=list(FIELDS))
    return result
