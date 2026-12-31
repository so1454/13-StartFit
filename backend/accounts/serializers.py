from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed

from .models import UserFollowing

User = get_user_model()


def _validate_interest_fields(value):
    if value is None:
        return []
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise serializers.ValidationError("관심 산업 분야는 문자열 목록이어야 합니다.")
    return list(dict.fromkeys(item.strip() for item in value if item.strip()))


class UserCompactSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "email",
            "nickname",
            "startup_stage",
            "interest_fields",
        )


class SignupSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    email = serializers.EmailField(max_length=254)
    password1 = serializers.CharField(write_only=True, min_length=8)
    password2 = serializers.CharField(write_only=True, min_length=8)
    nickname = serializers.CharField(max_length=50)
    startup_stage = serializers.ChoiceField(
        choices=User.StartupStage.choices
    )
    interest_fields = serializers.JSONField(required=False, default=list)

    def validate_username(self, value):
        cleaned = User.normalize_username((value or "").strip())
        if not cleaned:
            raise serializers.ValidationError("아이디를 입력해 주세요.")
        try:
            User.username_validator(cleaned)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc
        if User.objects.filter(username__iexact=cleaned).exists():
            raise serializers.ValidationError("이미 사용 중인 아이디입니다.")
        return cleaned

    def validate_email(self, value):
        cleaned = value.strip().lower()
        if User.objects.filter(email__iexact=cleaned).exists():
            raise serializers.ValidationError("이미 등록된 이메일입니다.")
        return cleaned

    def validate_nickname(self, value):
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("닉네임을 입력해 주세요.")
        return cleaned

    def validate_interest_fields(self, value):
        return _validate_interest_fields(value)

    def validate(self, attrs):
        if attrs["password1"] != attrs["password2"]:
            raise serializers.ValidationError({"password2": ["비밀번호가 일치하지 않습니다."]})
        candidate = User(
            username=attrs["username"],
            email=attrs["email"],
            nickname=attrs["nickname"],
        )
        validate_password(attrs["password1"], user=candidate)
        return attrs

    def create(self, validated_data):
        try:
            return User.objects.create_user(
                username=validated_data["username"],
                email=validated_data["email"],
                password=validated_data["password1"],
                nickname=validated_data["nickname"],
                startup_stage=validated_data["startup_stage"],
                interest_fields=validated_data.get("interest_fields", []),
            )
        except IntegrityError as exc:
            raise serializers.ValidationError(
                {"username": ["이미 사용 중인 아이디 또는 이메일입니다."]}
            ) from exc


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        user = authenticate(
            request=self.context.get("request"),
            username=attrs.get("username", "").strip(),
            password=attrs.get("password", ""),
        )
        if user is None:
            raise AuthenticationFailed("아이디 또는 비밀번호가 올바르지 않습니다.")
        if not user.is_active:
            raise AuthenticationFailed("비활성화된 계정입니다.")
        attrs["user"] = user
        return attrs


class UserMeSerializer(serializers.ModelSerializer):
    idea_count = serializers.SerializerMethodField()
    post_count = serializers.SerializerMethodField()
    bookmark_count = serializers.SerializerMethodField()
    follower_count = serializers.SerializerMethodField()
    following_count = serializers.SerializerMethodField()

    def validate_nickname(self, value):
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("닉네임을 비워둘 수 없습니다.")
        return cleaned

    def validate_interest_fields(self, value):
        return _validate_interest_fields(value)

    def get_idea_count(self, obj):
        return obj.ideas.count()

    def get_post_count(self, obj):
        rel = getattr(obj, "community_posts", None)
        return rel.count() if rel is not None else 0

    def get_bookmark_count(self, obj):
        rel = getattr(obj, "post_bookmarks", None)
        return rel.count() if rel is not None else 0

    def get_follower_count(self, obj):
        return obj.follower_relations.count()

    def get_following_count(self, obj):
        return obj.following_relations.count()

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "email",
            "nickname",
            "startup_stage",
            "interest_fields",
            "bio",
            "idea_count",
            "post_count",
            "bookmark_count",
            "follower_count",
            "following_count",
            "date_joined",
        )
        read_only_fields = ("id", "username", "email", "date_joined")


class PublicUserProfileSerializer(serializers.ModelSerializer):
    post_count = serializers.SerializerMethodField()
    follower_count = serializers.SerializerMethodField()
    following_count = serializers.SerializerMethodField()
    is_following = serializers.SerializerMethodField()

    def get_post_count(self, obj):
        rel = getattr(obj, "community_posts", None)
        return rel.count() if rel is not None else 0

    def get_follower_count(self, obj):
        return obj.follower_relations.count()

    def get_following_count(self, obj):
        return obj.following_relations.count()

    def get_is_following(self, obj):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated or request.user.pk == obj.pk:
            return False
        return UserFollowing.objects.filter(from_user=request.user, to_user=obj).exists()

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "nickname",
            "startup_stage",
            "interest_fields",
            "bio",
            "post_count",
            "follower_count",
            "following_count",
            "is_following",
            "date_joined",
        )
