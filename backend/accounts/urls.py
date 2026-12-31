from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    LoginView,
    LogoutView,
    PublicUserProfileView,
    SignupView,
    UserFollowToggleView,
    UserMeView,
)

app_name = "accounts"

urlpatterns = [
    path("signup/", SignupView.as_view(), name="signup"),
    path("login/", LoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("me/", UserMeView.as_view(), name="me"),
    path("users/<str:username>/", PublicUserProfileView.as_view(), name="user-profile"),
    path("users/<str:username>/follow/", UserFollowToggleView.as_view(), name="user-follow"),
]
