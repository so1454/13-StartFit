from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.generics import RetrieveAPIView, RetrieveUpdateAPIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from startfit.db_utils import toggle_unique_relation

from .models import UserFollowing
from .serializers import (
    LoginSerializer,
    PublicUserProfileSerializer,
    SignupSerializer,
    UserCompactSerializer,
    UserMeSerializer,
)

User = get_user_model()


class SignupView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = SignupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        refresh = RefreshToken.for_user(user)
        return Response(
            {
                "user": UserCompactSerializer(user).data,
                "access": str(refresh.access_token),
                "refresh": str(refresh),
            },
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        refresh = RefreshToken.for_user(user)
        return Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "user": {
                    "id": user.pk,
                    "username": user.username,
                    "nickname": user.nickname or user.username,
                    "startup_stage": user.startup_stage,
                },
            },
            status=status.HTTP_200_OK,
        )


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh_token = request.data.get("refresh") if isinstance(request.data, dict) else None
        if not refresh_token or not isinstance(refresh_token, str):
            raise ValidationError({"refresh": ["로그아웃할 refresh 토큰을 입력해 주세요."]})
        try:
            token = RefreshToken(refresh_token)
        except TokenError as exc:
            raise ValidationError({"refresh": ["유효하지 않거나 이미 만료된 refresh 토큰입니다."]}) from exc

        token_user_id = token.payload.get("user_id")
        if token_user_id is None or str(token_user_id) != str(request.user.pk):
            raise PermissionDenied("본인의 refresh 토큰만 로그아웃할 수 있습니다.")

        try:
            token.blacklist()
        except TokenError as exc:
            raise ValidationError({"refresh": ["유효하지 않거나 이미 만료된 refresh 토큰입니다."]}) from exc
        return Response({"detail": "로그아웃되었습니다."}, status=status.HTTP_200_OK)


class UserMeView(RetrieveUpdateAPIView):
    serializer_class = UserMeSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        return self.request.user


class PublicUserProfileView(RetrieveAPIView):
    serializer_class = PublicUserProfileSerializer
    permission_classes = [AllowAny]
    lookup_field = "username"
    queryset = User.objects.filter(is_active=True)


class UserFollowToggleView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, username):
        target = get_object_or_404(User, username=username, is_active=True)
        if target.pk == request.user.pk:
            raise ValidationError({"detail": "자기 자신은 팔로우할 수 없습니다."})

        is_following = toggle_unique_relation(
            UserFollowing, from_user=request.user, to_user=target
        )

        return Response(
            {
                "target_username": target.username,
                "is_following": is_following,
                "follower_count": target.follower_relations.count(),
            },
            status=status.HTTP_200_OK,
        )
