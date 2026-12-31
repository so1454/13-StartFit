from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import Comment, CommunityPost

User = get_user_model()


class CommunityAuthorSerializer(serializers.ModelSerializer):
    nickname = serializers.SerializerMethodField()

    def get_nickname(self, obj):
        return obj.nickname or obj.username

    class Meta:
        model = User
        fields = ("id", "username", "nickname", "startup_stage")


class CommunityPostSerializer(serializers.ModelSerializer):
    author = CommunityAuthorSerializer(read_only=True)
    like_count = serializers.SerializerMethodField()
    bookmark_count = serializers.SerializerMethodField()
    comment_count = serializers.SerializerMethodField()
    is_liked = serializers.SerializerMethodField()
    is_bookmarked = serializers.SerializerMethodField()

    def validate_title(self, value):
        cleaned = (value or "").strip()
        if not cleaned:
            raise serializers.ValidationError("제목을 입력해 주세요.")
        return cleaned

    def validate_content(self, value):
        cleaned = (value or "").strip()
        if not cleaned:
            raise serializers.ValidationError("내용을 입력해 주세요.")
        return cleaned

    def validate_tags(self, value):
        if value is None:
            return []
        if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
            raise serializers.ValidationError("태그는 문자열 목록이어야 합니다.")
        return list(dict.fromkeys(item.strip() for item in value if item.strip()))[:10]

    def get_like_count(self, obj):
        if hasattr(obj, "annotated_like_count"):
            return obj.annotated_like_count
        return obj.likes.count()

    def get_bookmark_count(self, obj):
        if hasattr(obj, "annotated_bookmark_count"):
            return obj.annotated_bookmark_count
        return obj.bookmarks.count()

    def get_comment_count(self, obj):
        if hasattr(obj, "annotated_comment_count"):
            return obj.annotated_comment_count
        return obj.comments.count()

    def get_is_liked(self, obj):
        if hasattr(obj, "annotated_is_liked"):
            return bool(obj.annotated_is_liked)
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return False
        return obj.likes.filter(user=request.user).exists()

    def get_is_bookmarked(self, obj):
        if hasattr(obj, "annotated_is_bookmarked"):
            return bool(obj.annotated_is_bookmarked)
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return False
        return obj.bookmarks.filter(user=request.user).exists()

    class Meta:
        model = CommunityPost
        fields = (
            "id",
            "author",
            "category",
            "title",
            "content",
            "tags",
            "public_summary",
            "view_count",
            "like_count",
            "bookmark_count",
            "comment_count",
            "is_liked",
            "is_bookmarked",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "author", "view_count", "created_at", "updated_at")


class CommentSerializer(serializers.ModelSerializer):
    author = CommunityAuthorSerializer(read_only=True)
    post_id = serializers.IntegerField(source="post.pk", read_only=True)
    parent_id = serializers.IntegerField(required=False, allow_null=True)

    def validate_content(self, value):
        cleaned = (value or "").strip()
        if not cleaned:
            raise serializers.ValidationError("댓글 내용을 입력해 주세요.")
        return cleaned

    def validate_parent_id(self, value):
        if self.instance is not None:
            if value != self.instance.parent_id:
                raise serializers.ValidationError("댓글 수정 시 부모 댓글은 변경할 수 없습니다.")
            return value
        if value is None:
            return None
        post = self.context.get("post")
        parent = Comment.objects.filter(pk=value).first()
        if parent is None:
            raise serializers.ValidationError("부모 댓글을 찾을 수 없습니다.")
        if post is not None and parent.post_id != post.pk:
            raise serializers.ValidationError("같은 게시글의 댓글에만 답글을 작성할 수 있습니다.")
        return value

    def create(self, validated_data):
        parent_id = validated_data.pop("parent_id", None)
        return Comment.objects.create(
            post=self.context["post"],
            author=self.context["request"].user,
            parent_id=parent_id,
            **validated_data,
        )

    def update(self, instance, validated_data):
        validated_data.pop("parent_id", None)
        return super().update(instance, validated_data)

    class Meta:
        model = Comment
        fields = (
            "id",
            "post_id",
            "parent_id",
            "author",
            "content",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "post_id", "author", "created_at", "updated_at")
