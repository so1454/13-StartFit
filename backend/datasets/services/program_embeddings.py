"""공고 임베딩 배치. 공용 GMS 클라이언트와 기존 JSON 필드를 재사용한다."""
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
import json

from django.db import transaction
from django.utils import timezone

from analyses.services.ai_client import (
    DEFAULT_EMBEDDING_DIMENSIONS, DEFAULT_EMBEDDING_MODEL,
    get_text_embedding, is_valid_embedding,
)
from datasets.models import SupportProgram
from .kstartup_normalizer import clean_text
from .program_importer import embedding_content

TEXT_VERSION = "program-v1-1800"
MAX_TEXT_CHARACTERS = 1800
META_KEY = "embedding"


class ProgramEmbeddingError(ValueError):
    pass


@dataclass
class EmbeddingResult:
    generated: int = 0
    skipped: int = 0
    failed: int = 0
    stale: int = 0
    planned: int = 0
    limit_reached: bool = False
    stopped_after_failures: bool = False


def program_content(program):
    return {
        "title": program.title, "program_category": program.program_category,
        "eligibility_summary": program.eligibility_summary,
        "hashtags": program.hashtags, "source_payload": program.source_payload,
    }


def source_hash(program):
    try:
        text = json.dumps(
            embedding_content(program_content(program)),
            ensure_ascii=False, separators=(",", ":"), allow_nan=False,
        )
    except (TypeError, ValueError):
        raise ProgramEmbeddingError("공고 텍스트 형식을 확인해주세요.") from None
    return sha256(text.encode("utf-8")).hexdigest()


def embedding_text(program):
    meta = program.normalization
    tags = ", ".join(str(tag) for tag in program.hashtags if isinstance(tag, str))
    fields = (
        ("공고명", program.title, 300),
        ("지원유형", program.program_category, 40),
        ("지원내용", meta.get("support_summary", ""), 600),
        ("사업개요", meta.get("description", ""), 500),
        ("키워드", tags, 120),
        ("신청조건 참고", program.eligibility_summary, 250),
    )
    parts = []
    for label, value, length in fields:
        value = clean_text(value)
        if value:
            parts.append(f"{label}: {value[:length]}")
    return "\n".join(parts)[:MAX_TEXT_CHARACTERS]


def _fingerprint(program):
    text = embedding_text(program)
    return text, {
        "model": DEFAULT_EMBEDDING_MODEL,
        "dimensions": DEFAULT_EMBEDDING_DIMENSIONS,
        "text_version": TEXT_VERSION,
        "source_hash": source_hash(program),
        "text_hash": sha256(text.encode("utf-8")).hexdigest(),
    }


def has_current_embedding(program, fingerprint=None):
    if fingerprint is None:
        _, fingerprint = _fingerprint(program)
    meta = program.normalization.get(META_KEY)
    return (
        isinstance(meta, dict) and meta.get("status") == "ready"
        and all(meta.get(key) == value for key, value in fingerprint.items())
        and is_valid_embedding(program.embedding_vector)
    )


def _save_result(pk, expected, vector):
    """API 대기 중 원문이 바뀌면 이전 텍스트 벡터를 저장하지 않는다."""
    with transaction.atomic():
        current = SupportProgram.objects.select_for_update().filter(pk=pk).first()
        if current is None:
            return "stale"
        _, now_fingerprint = _fingerprint(current)
        if now_fingerprint != expected:
            return "stale"
        payload = deepcopy(current.source_payload)
        normalization = payload.setdefault("normalization", {})
        at = timezone.now().isoformat(timespec="seconds")
        if vector is None:
            if has_current_embedding(current, expected):
                # 강제 재생성 실패여도 유효한 기존 벡터를 지우지 않는다.
                meta = deepcopy(normalization[META_KEY])
                meta["last_attempt_status"] = "failed"
                meta["last_attempt_at"] = at
            else:
                meta = {**expected, "status": "failed", "last_attempt_at": at}
                current.embedding_vector = None
        else:
            meta = {**expected, "status": "ready", "generated_at": at}
            current.embedding_vector = [float(value) for value in vector]
        normalization[META_KEY] = meta
        current.source_payload = payload
        current.save(update_fields=["embedding_vector", "source_payload"])
    return "failed" if vector is None else "generated"


def embed_programs(queryset, limit=20, force=False, dry_run=False, on_progress=None):
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise ProgramEmbeddingError("limit은 1~1000 사이 정수여야 합니다.")
    result = EmbeddingResult()
    attempts = 0
    consecutive_failures = 0
    for program in queryset.order_by("pk").iterator(chunk_size=100):
        text, fingerprint = _fingerprint(program)
        if not force and has_current_embedding(program, fingerprint):
            result.skipped += 1
            continue
        if attempts >= limit:
            result.limit_reached = True
            break
        attempts += 1
        if dry_run:
            result.planned += 1
            continue
        try:
            vector = get_text_embedding(text)
        except Exception:
            vector = None
        if not is_valid_embedding(vector):
            vector = None
        outcome = _save_result(program.pk, fingerprint, vector)
        setattr(result, outcome, getattr(result, outcome) + 1)
        consecutive_failures = consecutive_failures + 1 if outcome == "failed" else 0
        if on_progress:
            on_progress(attempts, result)
        if consecutive_failures >= 3:
            result.stopped_after_failures = True
            break
    return result
