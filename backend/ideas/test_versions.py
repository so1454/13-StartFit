from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from analyses.models import AnalysisReport
from .models import IdeaVersion, StartupIdea
from .services import _recommendation_diff


class VersionTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.owner = get_user_model().objects.create_user(username="owner")
        self.client.force_authenticate(self.owner)
        self.idea = StartupIdea.objects.create(title="문의 분류", user=self.owner)
        self.body = dict(problem_statement="반복 문의", target_customer="판매자",
                         solution_summary="문의 분류", preparation_stage="IDEA",
                         has_funding_need=False)
        self.v1 = self.idea.versions.create(**self.body)
        self.root = f"/api/v1/ideas/{self.idea.pk}/"
        self.url = self.root + "versions/"

    def create(self):
        response = self.client.post(self.url, self.body, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        return self.idea.versions.get(pk=response.data["id"])

    def test_delete_does_not_renumber_or_reuse_numbers(self):
        v2, v3 = self.create(), self.create()
        for v in [self.v1, v2, v3]:
            v.reports.create()
        for no, latest in [(2, 3), (3, 1)]:
            self.assertEqual(self.client.delete(f"{self.url}{no}/?revision=1").status_code, 204)
            self.idea.refresh_from_db()
            self.assertEqual(self.idea.latest_version_no, latest)
            self.assertEqual(self.idea.last_issued_version_no, 3)
        self.assertEqual(AnalysisReport.objects.get().idea_version_id, self.v1.pk)
        self.assertEqual(self.create().version_no, 4)

    def test_last_guard_and_concurrent_create(self):
        res = self.client.delete(self.url + "1/?revision=1")
        self.assertEqual(res.data["error"]["code"], "LAST_VERSION")
        self.create()
        res = self.client.delete(self.root + "?expected_last_version_no=1")
        self.assertEqual(res.data["error"]["code"], "VERSION_SET_CHANGED")
        self.client.delete(self.url + "2/?revision=1")
        self.assertEqual(self.client.delete(self.root+"?expected_last_version_no=1&revision=1").status_code, 204)

    def test_stale_and_non_owner_requests_preserve_versions(self):
        self.create()
        url = self.url+"1/?revision=3"
        self.assertEqual(self.client.delete(url).status_code, 409)
        self.assertEqual(self.client.delete(self.url+"1/").status_code, 400)
        other = get_user_model().objects.create_user(username="other")
        self.client.force_authenticate(other)
        self.assertEqual(self.client.delete(self.url+"1/?revision=1").status_code, 403)
        self.assertEqual(self.client.post(self.url, self.body, format="json").status_code, 403)
        self.assertEqual(self.client.get(self.root+"compare/").status_code, 403)
        self.assertEqual(IdeaVersion.objects.count(), 2)

    def test_copy_checks_revision_and_keeps_conversation_private(self):
        self.body.update(source_version_no=1, source_revision=2,
                         conversation={"messages": [{"role": "user", "content": "원문"}], "summary": "요약"})
        self.assertEqual(self.client.post(self.url, self.body, format="json").status_code, 409)
        self.body["source_revision"] = 1
        v2 = self.create()
        self.assertEqual(v2.conversation, self.body["conversation"])
        self.assertEqual(v2.revision, 1)
        self.assertIsNone(v2.analysis_started_at)
        self.assertNotIn("원문", str(self.client.get("/api/v1/ideas/").data))
        self.assertEqual(self.v1.conversation, {})

    def test_recommendation_changes_require_current_track_b(self):
        r1 = self.v1.reports.create()
        r2 = self.create().reports.create()
        args = [{"report_id": r.pk} for r in [r1, r2]]
        self.assertIsNone(_recommendation_diff(*args))
        for r, keys in [(r1, ["a", "b"]), (r2, ["b", "c"])]:
            for rank, key in enumerate(keys, 1):
                r.recommendations.create(task_key=key, title=key, task_fingerprint=str(r.pk),
                                         priority_rank=rank, action_type="MARKET_VALIDATION")
        with patch("analyses.track_b.storage.result_current", return_value=True):
            self.assertEqual(_recommendation_diff(*args), {"added": ["c"], "removed": ["a"], "updated": ["b"]})

    def test_deleted_source_is_not_copied_and_old_revision_cannot_delete_last(self):
        v2 = self.create()
        self.client.delete(self.url+"2/?revision=1")
        response = self.client.post(self.url, {**self.body, "source_version_no": v2.version_no,
                                                "source_revision": 1}, format="json")
        self.assertEqual(response.status_code, 404)
        result = self.client.delete(self.root+"?expected_last_version_no=1&revision=2")
        self.assertEqual(result.data["error"]["code"], "REVISION_CONFLICT")
        self.assertTrue(self.idea.versions.filter(pk=self.v1.pk).exists())
