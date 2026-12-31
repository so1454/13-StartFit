from copy import deepcopy
from datetime import timedelta
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.conf import settings
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from datasets.models import SupportProgram
from datasets.services.program_bundle import (
    FIELDS, VERSION, import_program_export, read_program_export,
)
from datasets.services.program_embeddings import _fingerprint, has_current_embedding
from datasets.services.program_importer import ProgramImportError
from datasets.services.program_sources import valid_source
from datasets.test_kstartup_collection import row
from datasets.test_support_programs import apply

BUNDLE = settings.BASE_DIR.parent / "data/processed/support_programs/programs.json"


def serialize(program):
    values = {key: deepcopy(getattr(program, key)) for key in FIELDS}
    for key in ("apply_start_date", "apply_end_date", "collected_at"):
        if values[key] is not None:
            values[key] = values[key].isoformat()
    return values


def ready(program, amount=.01):
    _, fingerprint = _fingerprint(program)
    program.source_payload.setdefault("normalization", {})["embedding"] = {
        **fingerprint, "status": "ready", "generated_at": timezone.now().isoformat(),
    }
    program.embedding_vector = [amount] * 512
    return program


class ProgramBundleTests(TestCase):
    def setUp(self):
        apply([row()])
        self.program = ready(SupportProgram.objects.get())
        SupportProgram.objects.all().delete()
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "programs.json"

    def write(self, rows=None, **changes):
        payload = {
            "bundle_version": VERSION, "source_name": "KSTARTUP",
            "exported_at": timezone.now().isoformat(),
            "programs": rows if rows is not None else [serialize(self.program)],
        }
        payload.update(changes)
        self.path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return self.path

    def test_repository_bundle_restores_134_current_vectors_and_public_api(self):
        programs = read_program_export(BUNDLE)
        self.assertEqual(len(programs), 134)
        self.assertTrue(all(has_current_embedding(program) for program in programs))
        self.assertEqual(sum(p.normalization.get("recruiting_flag") == "Y" for p in programs), 114)
        self.assertEqual(sum(p.normalization.get("recruiting_flag") == "N" for p in programs), 20)
        with patch("datasets.services.program_embeddings.get_text_embedding") as api:
            output = StringIO()
            call_command("import_support_program_bundle", stdout=output)
            self.assertEqual(SupportProgram.objects.count(), 134)
            self.assertTrue(all(has_current_embedding(p) for p in SupportProgram.objects.all()))
            result = import_program_export(read_program_export(BUNDLE))
            self.assertEqual((result.created, result.updated, result.unchanged, result.embeddings_restored), (0, 0, 134, 0))
            api.assert_not_called()
        from analyses.track_b.program_data import program_snapshot
        from analyses.track_b.programs import vector_similarity
        snapshots = [program_snapshot(p) for p in SupportProgram.objects.all()]
        self.assertTrue(all(p["embedding"]["current"] for p in snapshots))
        first = snapshots[0]["embedding"]
        self.assertAlmostEqual(vector_similarity(first, first), 1.0)
        response = APIClient().get("/api/v1/datasets/programs/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 134)

    def test_dry_run_does_not_write(self):
        programs = read_program_export(self.write())
        result = import_program_export(programs, dry_run=True)
        self.assertEqual((result.created, result.embeddings_restored), (1, 1))
        self.assertEqual(SupportProgram.objects.count(), 0)

    def test_bad_vector_or_binding_or_database_identity_is_rejected_before_writes(self):
        original = serialize(self.program)
        mutations = []
        item = deepcopy(original); item["embedding_vector"] = [1.0] * 511; mutations.append(item)
        item = deepcopy(original); item["embedding_vector"][0] = float("nan"); mutations.append(item)
        item = deepcopy(original); item["title"] += " modified"; mutations.append(item)
        item = deepcopy(original); item["source_payload"]["normalization"]["embedding"]["text_hash"] = "0" * 64; mutations.append(item)
        item = deepcopy(original); item["id"] = 99; mutations.append(item)
        item = deepcopy(original); item["source_payload"]["account"] = {}; mutations.append(item)
        for item in mutations:
            with self.subTest(mutation=item.keys()), self.assertRaises(ProgramImportError):
                read_program_export(self.write([item]))
        self.assertFalse(SupportProgram.objects.exists())

    def test_duplicate_identity_and_unknown_top_level_data_are_rejected(self):
        original = serialize(self.program)
        with self.assertRaises(ProgramImportError):
            read_program_export(self.write([original, original]))
        with self.assertRaises(ProgramImportError):
            read_program_export(self.write(accounts=[]))

    def test_missing_vector_is_restored_without_replacing_newer_observation(self):
        current = deepcopy(self.program)
        current.pk = None
        current.collected_at += timedelta(days=1)
        current.embedding_vector = None
        current.source_payload["normalization"].pop("embedding")
        current.save()
        stamp = current.collected_at
        result = import_program_export(read_program_export(self.write()))
        current.refresh_from_db()
        self.assertEqual((result.stale, result.embeddings_restored), (1, 1))
        self.assertEqual(current.collected_at, stamp)
        self.assertTrue(has_current_embedding(current))

    def test_newer_local_text_and_vector_are_not_replaced(self):
        current = deepcopy(self.program)
        current.pk = None
        current.title += " local newer"
        current.collected_at += timedelta(days=1)
        ready(current, .05).save()
        before = serialize(current)
        result = import_program_export(read_program_export(self.write()))
        current.refresh_from_db()
        self.assertEqual((result.stale, result.embeddings_restored), (1, 0))
        self.assertEqual(serialize(current), before)

    def test_newer_incoming_text_updates_with_its_matching_vector(self):
        current = deepcopy(self.program)
        current.pk = None
        current.save()
        incoming = deepcopy(self.program)
        incoming.title += " updated"
        incoming.collected_at += timedelta(days=1)
        ready(incoming, .08)
        result = import_program_export(read_program_export(self.write([serialize(incoming)])))
        current.refresh_from_db()
        self.assertEqual((result.updated, result.embeddings_restored), (1, 1))
        self.assertEqual(current.title, incoming.title)
        self.assertEqual(current.embedding_vector, incoming.embedding_vector)
        self.assertTrue(has_current_embedding(current))

    def test_same_timestamp_conflict_rolls_back_earlier_new_rows(self):
        current = deepcopy(self.program)
        current.pk = None
        current.title += " local conflict"
        ready(current).save()
        extra = deepcopy(self.program)
        extra.external_id = "separate-notice"
        with self.assertRaises(ProgramImportError):
            import_program_export([extra, self.program])
        self.assertEqual(SupportProgram.objects.count(), 1)
        current.refresh_from_db()
        self.assertIn("local conflict", current.title)

    def test_existing_current_vector_and_fresher_official_source_are_preserved(self):
        original = next(p for p in read_program_export(BUNDLE)
                        if valid_source(p, p.source_payload.get("eligibility_source")))
        current = deepcopy(original)
        current.collected_at += timedelta(days=1)
        ready(current, .05)
        source = current.source_payload["eligibility_source"]
        source["retrieved_at"] = (timezone.now() + timedelta(days=1)).isoformat()
        current.save()
        before = serialize(current)
        result = import_program_export([original])
        current.refresh_from_db()
        self.assertEqual(result.embeddings_restored, 0)
        self.assertEqual(serialize(current), before)

    def test_unrelated_notice_and_personal_records_are_untouched(self):
        from django.contrib.auth import get_user_model
        from ideas.models import StartupIdea
        user = get_user_model().objects.create_user(username="bundle-owner", startup_stage="EARLY")
        idea = StartupIdea.objects.create(user=user, title="private idea")
        unrelated = deepcopy(self.program)
        unrelated.pk = None
        unrelated.external_id = "unrelated"
        unrelated.save()
        import_program_export(read_program_export(self.write()))
        self.assertTrue(SupportProgram.objects.filter(pk=unrelated.pk).exists())
        self.assertTrue(get_user_model().objects.filter(pk=user.pk).exists())
        self.assertTrue(StartupIdea.objects.filter(pk=idea.pk, title="private idea").exists())
