from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

User = get_user_model()


class AccountsAuthProfileFollowTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.other = User.objects.create_user(
            username="founder_lee",
            email="lee@example.com",
            password="Password!123",
            nickname="이창업",
            startup_stage=User.StartupStage.EARLY,
            interest_fields=["FinTech"],
        )

    def test_signup_requires_explicit_stage(self):
        response = self.client.post("/api/v1/accounts/signup/", {
            "username": "newfounder", "email": "new@example.com", "nickname": "대표",
            "password1": "Startup!2026", "password2": "Startup!2026",
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("startup_stage", response.json()["error"]["details"])

    def test_signup_login_refresh_and_logout_blacklist(self):
        signup_res = self.client.post(
            "/api/v1/accounts/signup/",
            {
                "username": "founder_kim",
                "email": "KIM@Example.com",
                "password1": "Startup!2026",
                "password2": "Startup!2026",
                "nickname": "김창업",
                "startup_stage": "PRE_STARTUP",
                "interest_fields": ["AI/ML", "SaaS/Cloud", "AI/ML"],
            },
            format="json",
        )
        self.assertEqual(signup_res.status_code, 201)
        signup_body = signup_res.json()
        self.assertEqual(signup_body["user"]["email"], "kim@example.com")
        self.assertEqual(signup_body["user"]["interest_fields"], ["AI/ML", "SaaS/Cloud"])
        self.assertIn("access", signup_body)
        self.assertIn("refresh", signup_body)

        # Duplicate username/email fails with 400
        dup_res = self.client.post(
            "/api/v1/accounts/signup/",
            {
                "username": "founder_kim",
                "email": "other@example.com",
                "password1": "Startup!2026",
                "password2": "Startup!2026",
                "nickname": "중복",
                "startup_stage": "EARLY",
            },
            format="json",
        )
        self.assertEqual(dup_res.status_code, 400)

        # Wrong password -> 401
        bad_login = self.client.post(
            "/api/v1/accounts/login/",
            {"username": "founder_kim", "password": "wrong-password"},
            format="json",
        )
        self.assertEqual(bad_login.status_code, 401)

        # Valid login
        login_res = self.client.post(
            "/api/v1/accounts/login/",
            {"username": "founder_kim", "password": "Startup!2026"},
            format="json",
        )
        self.assertEqual(login_res.status_code, 200)
        access = login_res.json()["access"]
        refresh = login_res.json()["refresh"]

        # Refresh token rotation
        refresh_res = self.client.post(
            "/api/v1/accounts/token/refresh/",
            {"refresh": refresh},
            format="json",
        )
        self.assertEqual(refresh_res.status_code, 200)
        new_access = refresh_res.json()["access"]
        new_refresh = refresh_res.json()["refresh"]

        # Logout requires auth and blacklists refresh
        self.assertEqual(
            self.client.post("/api/v1/accounts/logout/", {"refresh": new_refresh}, format="json").status_code,
            401,
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {new_access}")
        logout_res = self.client.post(
            "/api/v1/accounts/logout/",
            {"refresh": new_refresh},
            format="json",
        )
        self.assertEqual(logout_res.status_code, 200)

        # Blacklisted refresh token cannot be reused
        reused_res = self.client.post(
            "/api/v1/accounts/token/refresh/",
            {"refresh": new_refresh},
            format="json",
        )
        self.assertEqual(reused_res.status_code, 401)
        _ = access

    def test_me_profile_update_public_profile_and_follow_toggle(self):
        user = User.objects.create_user(
            username="founder_park",
            email="park@example.com",
            password="Password!123",
            nickname="박대표",
        )
        # Unauthenticated /me -> 401
        self.assertEqual(self.client.get("/api/v1/accounts/me/").status_code, 401)

        # Public profile hides email
        pub_res = self.client.get("/api/v1/accounts/users/founder_lee/")
        self.assertEqual(pub_res.status_code, 200)
        self.assertNotIn("email", pub_res.json())
        self.assertFalse(pub_res.json()["is_following"])

        self.client.force_authenticate(user=user)
        me_patch = self.client.patch(
            "/api/v1/accounts/me/",
            {"nickname": "박창업", "startup_stage": "EARLY", "bio": "B2B SaaS 준비 중"},
            format="json",
        )
        self.assertEqual(me_patch.status_code, 200)
        self.assertEqual(me_patch.json()["nickname"], "박창업")
        self.assertEqual(me_patch.json()["startup_stage"], "EARLY")
        self.assertEqual(me_patch.json()["bio"], "B2B SaaS 준비 중")

        # Self-follow -> 400
        self.assertEqual(
            self.client.post("/api/v1/accounts/users/founder_park/follow/").status_code,
            400,
        )

        # Follow -> True (1), Unfollow -> False (0)
        follow1 = self.client.post("/api/v1/accounts/users/founder_lee/follow/")
        self.assertEqual(follow1.status_code, 200)
        self.assertTrue(follow1.json()["is_following"])
        self.assertEqual(follow1.json()["follower_count"], 1)

        pub_after = self.client.get("/api/v1/accounts/users/founder_lee/")
        self.assertTrue(pub_after.json()["is_following"])

        follow2 = self.client.post("/api/v1/accounts/users/founder_lee/follow/")
        self.assertEqual(follow2.status_code, 200)
        self.assertFalse(follow2.json()["is_following"])
        self.assertEqual(follow2.json()["follower_count"], 0)

    def test_unicode_fullwidth_duplicate_username_returns_400_and_logout_rejects_other_token(self):
        # "founder_lee" already exists; fullwidth "ｆounder_lee" normalizes to "founder_lee"
        dup_unicode = self.client.post(
            "/api/v1/accounts/signup/",
            {
                "username": "ｆounder_lee",
                "email": "unicode@example.com",
                "password1": "Startup!2026",
                "password2": "Startup!2026",
                "nickname": "유니코드",
                "startup_stage": "EARLY",
            },
            format="json",
        )
        self.assertEqual(dup_unicode.status_code, 400)

        attacker = User.objects.create_user(
            username="attacker",
            email="attacker@example.com",
            password="Password!123",
        )
        victim_refresh = RefreshToken.for_user(self.other)
        self.client.force_authenticate(user=attacker)
        logout_res = self.client.post(
            "/api/v1/accounts/logout/",
            {"refresh": str(victim_refresh)},
            format="json",
        )
        self.assertEqual(logout_res.status_code, 403)

        # Victim's refresh token must remain usable (not blacklisted)
        refresh_res = self.client.post(
            "/api/v1/accounts/token/refresh/",
            {"refresh": str(victim_refresh)},
            format="json",
        )
        self.assertEqual(refresh_res.status_code, 200)
