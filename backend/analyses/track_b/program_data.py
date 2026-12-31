"""Read-only adapter for the existing SupportProgram model; no schema or ETL changes."""
from copy import deepcopy

from .programs import QUALIFICATION_FIELDS, validate_program


def program_snapshot(program):
    from datasets.services.program_embeddings import has_current_embedding
    from datasets.services.kstartup_normalizer import clean_text

    from datasets.services.program_sources import valid_source

    meta = program.normalization
    raw = program.source_payload.get("raw", {})
    qualification_fields = (
        "aply_trgt", "aply_trgt_ctnt", "aply_excl_trgt_ctnt", "supt_regin",
        "biz_enyy", "biz_trgt_age", "prfn_matr",
    )
    sections = {key: clean_text(raw.get(key)) for key in QUALIFICATION_FIELDS}
    source = program.source_payload.get("eligibility_source")
    bound_source = source if valid_source(program, source) else None
    if bound_source:
        sections.update({key: clean_text(value) for key, value in bound_source["sections"].items()})
    eligibility_text = "\n".join(dict.fromkeys(
        text for text in [clean_text(program.eligibility_summary),
                          *(sections[key] for key in qualification_fields)] if text
    ))
    embedding = None
    if has_current_embedding(program):
        embedding = {
            "model": meta["embedding"]["model"], "dimensions": meta["embedding"]["dimensions"],
            "values": deepcopy(program.embedding_vector), "current": True,
        }
    result = {
        "id": program.pk, "source_name": program.source_name, "external_id": program.external_id,
        "title": program.title, "category": program.program_category, "target_stage": program.target_stage,
        "start_date": program.apply_start_date.isoformat() if program.apply_start_date else None,
        "end_date": program.apply_end_date.isoformat() if program.apply_end_date else None,
        "always_open": program.is_always_open, "recruiting": meta.get("recruiting_flag"),
        "period_valid": meta.get("period_valid") is True,
        "eligibility_text": eligibility_text, "qualification_sections": sections,
        "description": "\n".join(filter(None, (clean_text(meta.get("description")), clean_text(meta.get("support_summary"))))),
        "hashtags": list(program.hashtags), "source_url": bound_source["source_url"] if bound_source else program.detail_url,
        "collected_at": program.collected_at.isoformat(), "embedding": embedding,
    }
    if bound_source:
        result["eligibility_source_evidence"] = {
            "version": bound_source["version"], "source_url": bound_source["source_url"],
            "sections": deepcopy(bound_source["sections"]),
            "attachments": deepcopy(bound_source.get("attachments", [])),
        }
        result["source_provenance"] = {
            "status": bound_source["status"], "source_url": bound_source["source_url"],
            "retrieved_at": bound_source["retrieved_at"], "document_sha256": bound_source["document_sha256"],
            "missing_sections": list(bound_source["missing_sections"]),
        }
    else:
        result["source_provenance"] = {"status": "STALE" if source else "NOT_ENRICHED"}
    validate_program(result)
    return result
