from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import OperationalError
from django.test import TestCase
from rest_framework.test import APIClient

from community.models import Comment, CommunityPost, CommunityPostLike

User = get_user_model()


class CommunityApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.author = User.objects.create_user(
            username="writer1",
            password="Password!123",
            nickname="작성자",
        )
        self.other = User.objects.create_user(
            username="reader1",
            password="Password!123",
            nickname="독자",
        )
        self.post = CommunityPost.objects.create(
            author=self.author,
            category=CommunityPost.Category.QNA,
            title="예비창업패키지 MVP 기준 질문",
            content="프로토타입만으로 지원 가능한지 궁금합니다.",
            tags=["AI/ML", "지원사업"],
        )

    def test_shared_history_filters_before_pagination_and_excludes_revoked_posts(self):
        url = "/api/v1/community/posts/"
        params = {"shared": "true", "page_size": 1}
        self.assertEqual(self.client.get(url, params).status_code, 401)
        self.client.force_authenticate(self.author)
        for author, summary in [(self.author, "첫 요약"), (self.author, "둘째 요약"),
                                (self.other, "타인 요약"), (self.author, "")]:
            CommunityPost.objects.create(
                author=author, title="공유 테스트", content="본문", public_summary=summary,
            )
        first = self.client.get(url, params).data
        self.assertEqual(first["count"], 2)
        row = first["results"][0]
        self.assertEqual(row["public_summary"], "둘째 요약")
        second = self.client.get(url, {**params, "mine": "true", "page": 2}).data
        self.assertEqual(second["results"][0]["public_summary"], "첫 요약")
        self.client.patch(f"{url}{row['id']}/", {"public_summary": ""}, format="json")
        self.assertEqual(self.client.get(url, params).data["count"], 1)
        self.assertEqual(self.client.get(url, {"mine": "true"}).data["count"], 4)

    def test_only_explicit_summary_is_shared_and_can_be_removed(self):
        self.client.force_authenticate(self.author)
        url = "/api/v1/community/posts/"
        created = self.client.post(url, {"title": "질문", "content": "본문"}, format="json")
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["public_summary"], "")
        detail = f"{url}{created.data['id']}/"
        self.client.patch(detail, {"public_summary": "공개 내용"}, format="json")
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(detail).data["public_summary"], "공개 내용")
        self.assertEqual(self.client.patch(detail, {"public_summary": ""}).status_code, 403)
        self.client.force_authenticate(self.author)
        self.client.patch(detail, {"public_summary": ""}, format="json")
        self.assertEqual(self.client.get(detail).data["public_summary"], "")

    def test_community_requires_login_and_enforces_author_permissions(self):
        # Unauthenticated -> 401 on list, detail, create, like, bookmark, comments
        self.assertEqual(self.client.get("/api/v1/community/posts/").status_code, 401)
        self.assertEqual(self.client.get(f"/api/v1/community/posts/{self.post.pk}/").status_code, 401)
        self.assertEqual(
            self.client.post(f"/api/v1/community/posts/{self.post.pk}/like/").status_code,
            401,
        )

        # Authenticated other user can read, like, bookmark, and comment, but cannot edit/delete post
        self.client.force_authenticate(user=self.other)
        detail = self.client.get(f"/api/v1/community/posts/{self.post.pk}/")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["view_count"], 1)

        self.assertEqual(
            self.client.patch(
                f"/api/v1/community/posts/{self.post.pk}/",
                {"title": "타인 수정 시도"},
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.delete(f"/api/v1/community/posts/{self.post.pk}/").status_code,
            403,
        )

        # Like & bookmark toggles
        like1 = self.client.post(f"/api/v1/community/posts/{self.post.pk}/like/")
        self.assertEqual(like1.status_code, 200)
        self.assertEqual(like1.json(), {"liked": True, "like_count": 1})
        like2 = self.client.post(f"/api/v1/community/posts/{self.post.pk}/like/")
        self.assertEqual(like2.json(), {"liked": False, "like_count": 0})

        bm1 = self.client.post(f"/api/v1/community/posts/{self.post.pk}/bookmark/")
        self.assertEqual(bm1.status_code, 200)
        self.assertEqual(bm1.json(), {"bookmarked": True, "bookmark_count": 1})

        # Create comment & reply
        c1 = self.client.post(
            f"/api/v1/community/posts/{self.post.pk}/comments/",
            {"content": "초기 실증 과제 먼저 추천합니다.", "parent_id": None},
            format="json",
        )
        self.assertEqual(c1.status_code, 201)
        c1_id = c1.json()["id"]

        c2 = self.client.post(
            f"/api/v1/community/posts/{self.post.pk}/comments/",
            {"content": "감사합니다!", "parent_id": c1_id},
            format="json",
        )
        self.assertEqual(c2.status_code, 201)
        self.assertEqual(c2.json()["parent_id"], c1_id)

        # Author of post cannot edit/delete other user's comment -> 403
        self.client.force_authenticate(user=self.author)
        self.assertEqual(
            self.client.patch(
                f"/api/v1/community/comments/{c1_id}/",
                {"content": "남의 댓글 수정"},
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.delete(f"/api/v1/community/comments/{c1_id}/").status_code,
            403,
        )

        # Comment author can edit & delete own comment
        self.client.force_authenticate(user=self.other)
        c_edit = self.client.patch(
            f"/api/v1/community/comments/{c2.json()['id']}/",
            {"content": "수정된 답글"},
            format="json",
        )
        self.assertEqual(c_edit.status_code, 200)
        self.assertEqual(c_edit.json()["content"], "수정된 답글")
        self.assertEqual(
            self.client.delete(f"/api/v1/community/comments/{c2.json()['id']}/").status_code,
            204,
        )
        self.assertEqual(Comment.objects.filter(post=self.post).count(), 1)

    def test_post_create_and_filters(self):
        self.client.force_authenticate(user=self.author)
        p2 = self.client.post(
            "/api/v1/community/posts/",
            {
                "category": "TEAM",
                "title": "백엔드/프론트 팀원 구합니다",
                "content": "AI SaaS 함께 개발할 분 찾습니다.",
                "tags": ["SaaS/Cloud", "팀빌딩"],
            },
            format="json",
        )
        self.assertEqual(p2.status_code, 201)

        # Filter by category & tag & search
        by_cat = self.client.get("/api/v1/community/posts/", {"category": "TEAM"})
        self.assertEqual(by_cat.status_code, 200)
        self.assertEqual(by_cat.json()["count"], 1)

        by_tag = self.client.get("/api/v1/community/posts/", {"tag": "ai/ml"})
        self.assertEqual(by_tag.status_code, 200)
        self.assertEqual(by_tag.json()["count"], 1)
        self.assertEqual(by_tag.json()["results"][0]["id"], self.post.pk)

        by_q = self.client.get("/api/v1/community/posts/", {"q": "프로토타입"})
        self.assertEqual(by_q.status_code, 200)
        self.assertEqual(by_q.json()["count"], 1)

    def test_comment_patch_rejects_parent_change_self_or_cross_post(self):
        other_post = CommunityPost.objects.create(
            author=self.author,
            category=CommunityPost.Category.FREE,
            title="다른 게시글",
            content="다른 게시글 내용",
        )
        other_comment = Comment.objects.create(
            post=other_post,
            author=self.other,
            content="다른 게시글 댓글",
        )
        own_comment = Comment.objects.create(
            post=self.post,
            author=self.other,
            content="원본 댓글",
        )

        self.client.force_authenticate(user=self.other)
        # Self-parent -> 400
        self_res = self.client.patch(
            f"/api/v1/community/comments/{own_comment.pk}/",
            {"parent_id": own_comment.pk},
            format="json",
        )
        self.assertEqual(self_res.status_code, 400)

        # Cross-post parent -> 400
        cross_res = self.client.patch(
            f"/api/v1/community/comments/{own_comment.pk}/",
            {"parent_id": other_comment.pk},
            format="json",
        )
        self.assertEqual(cross_res.status_code, 400)

        own_comment.refresh_from_db()
        self.assertIsNone(own_comment.parent_id)

    def test_like_toggle_recovers_from_transient_sqlite_database_locked(self):
        self.client.force_authenticate(user=self.other)
        original_get_or_create = CommunityPostLike.objects.get_or_create
        attempts = {"count": 0}

        def flaky_get_or_create(**kwargs):
            attempts["count"] += 1
            if attempts["count"] <= 2:
                raise OperationalError("database is locked")
            return original_get_or_create(**kwargs)

        with patch.object(CommunityPostLike.objects, "get_or_create", side_effect=flaky_get_or_create):
            res = self.client.post(f"/api/v1/community/posts/{self.post.pk}/like/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), {"liked": True, "like_count": 1})
        self.assertEqual(attempts["count"], 3)
